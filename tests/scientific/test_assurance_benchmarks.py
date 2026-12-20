"""Independent scientific benchmark suite for ESL v0.7.0 assurance."""

from __future__ import annotations

import math

import numpy as np
import pytest

from esl import Quantity, Quaternion, RotationMatrix
from esl.core.dimensions import DimensionVector
from esl.materials.models import Material, MaterialModel, MaterialProperty, MaterialPropertySet
from esl.spatial.frames import FrameCategory, ReferenceFrame
from esl.spatial.graph import FrameGraph
from esl.spatial.tensors import EngineeringTensor, TensorSymmetry
from esl.spatial.transforms import RigidTransformation
from esl.spatial.vectors import EngineeringVector, VectorCategory
from esl.symbolic.buckingham_pi import compute_buckingham_pi
from esl.symbolic.dimensional_analyzer import DimensionedSymbol, SymbolicDimensionAnalyzer
from esl.uncertainty.covariance import CorrelationMatrix, CovarianceMatrix
from esl.uncertainty.models import DistributionSpecification, DistributionType, UncertainQuantity
from esl.uncertainty.monte_carlo import propagate_monte_carlo
from esl.uncertainty.propagation import propagate_first_order


@pytest.mark.parametrize(
    ("val", "src", "dst", "expected", "rel_tol", "abs_tol"),
    [
        (1000.0, "mm", "m", 1.0, 1e-15, 0.0),
        (1.0, "inch", "m", 0.0254, 1e-15, 0.0),
        (1.0, "foot", "m", 0.3048, 1e-15, 0.0),
        (1.0, "pound", "kg", 0.45359237, 1e-12, 0.0),
        (1.0, "knot", "m/s", 1852.0 / 3600.0, 1e-12, 0.0),
        (1.0, "atm", "Pa", 101325.0, 1e-12, 0.0),
        (1.0, "deg", "rad", math.pi / 180.0, 1e-15, 0.0),
        (0.0, "degC", "K", 273.15, 1e-12, 1e-12),
        (32.0, "degF", "degC", 0.0, 0.0, 1e-12),
        (18.0, "delta_degF", "delta_K", 10.0, 1e-12, 0.0),
    ],
)
def test_authoritative_unit_benchmarks(
    val: float,
    src: str,
    dst: str,
    expected: float,
    rel_tol: float,
    abs_tol: float,
) -> None:
    q = Quantity(val, src)
    conv = q.to(dst)
    assert math.isclose(conv.value, expected, rel_tol=rel_tol, abs_tol=abs_tol)
    back = conv.to(src)
    assert math.isclose(back.value, val, rel_tol=1e-12, abs_tol=1e-12)


def test_spatial_active_rotations_and_gimbal_lock() -> None:
    # +90 deg active right-handed rotations
    assert np.allclose(RotationMatrix.rz(math.pi / 2).apply((1.0, 0.0, 0.0)), (0.0, 1.0, 0.0), atol=1e-12)
    assert np.allclose(RotationMatrix.rx(math.pi / 2).apply((0.0, 1.0, 0.0)), (0.0, 0.0, 1.0), atol=1e-12)
    assert np.allclose(RotationMatrix.ry(math.pi / 2).apply((0.0, 0.0, 1.0)), (1.0, 0.0, 0.0), atol=1e-12)

    # Gimbal lock at middle angle = +90 deg for ZYX
    r_gl = RotationMatrix.ry(math.pi / 2)
    eul = r_gl.to_euler("ZYX", intrinsic=True, unit="deg")
    assert eul.is_gimbal_lock()

    # Antipodal quaternion SLERP shortest-path (q vs -q)
    q1 = Quaternion.identity()
    q2 = Quaternion.from_axis_angle((0.0, 0.0, 1.0), math.radians(60.0))
    q2_neg = Quaternion(xyzw=tuple(-c for c in q2.xyzw))
    q_mid = q1.slerp(q2_neg, 0.5)
    expected_mid = Quaternion.from_axis_angle((0.0, 0.0, 1.0), math.radians(30.0))
    assert q_mid.is_equivalent(expected_mid, atol=1e-9)


def test_tensor_mohrs_circle_and_small_scale_symmetry() -> None:
    # Small-magnitude non-symmetric strain tensor (1e-10) must NOT pass SYMMETRIC check
    with pytest.raises(ValueError, match="symmetric"):
        EngineeringTensor.create(
            [[1e-10, 5e-10, 0.0], [0.0, 1e-10, 0.0], [0.0, 0.0, 1e-10]],
            "dimensionless",
            reference_frame="body",
            symmetry=TensorSymmetry.SYMMETRIC,
        )

    # Analytical Mohr's circle benchmark:
    # [[100, 20, 0], [20, 50, 0], [0, 0, 10]] MPa
    # sigma_1,2 = 75 +/- sqrt(25^2 + 20^2) = 75 +/- sqrt(1025)
    t = EngineeringTensor.create(
        [[100.0, 20.0, 0.0], [20.0, 50.0, 0.0], [0.0, 0.0, 10.0]],
        "MPa",
        reference_frame="body",
        kind="normal_stress",
        symmetry=TensorSymmetry.SYMMETRIC,
    )
    p1, p2, p3 = t.principal_values()
    s_avg = 75.0
    r = math.sqrt(1025.0)
    assert math.isclose(p1, s_avg + r, rel_tol=1e-12)
    assert math.isclose(p2, s_avg - r, rel_tol=1e-12)
    assert math.isclose(p3, 10.0, rel_tol=1e-12)

    # Invariants preserved under SO(3) rotation
    rot = RotationMatrix.from_axis_angle((1.0, 2.0, -1.0), 0.7)
    t_rot = t.rotate(rot, target_frame="global")
    i_orig = [x.value for x in t.invariants()]
    i_rot = [x.value for x in t_rot.invariants()]
    assert np.allclose(i_orig, i_rot, rtol=1e-11, atol=1e-11)


def test_frame_graph_cycle_consistency() -> None:
    fg = FrameGraph()
    fg.register_frame(ReferenceFrame(frame_id="A", name="Frame A", category=FrameCategory.LOCAL))
    fg.register_frame(ReferenceFrame(frame_id="B", name="Frame B", category=FrameCategory.LOCAL))
    fg.register_frame(ReferenceFrame(frame_id="C", name="Frame C", category=FrameCategory.LOCAL))

    t_ab = RigidTransformation.create("A", "B", rotation=RotationMatrix.rz(math.pi / 2), translation=(1.0, 0.0, 0.0))
    t_bc = RigidTransformation.create("B", "C", rotation=RotationMatrix.identity(), translation=(0.0, 2.0, 0.0))
    fg.register_transformation(t_ab)
    fg.register_transformation(t_bc)

    # Inconsistent closing edge A -> C must be rejected
    t_ac_bad = RigidTransformation.create("A", "C", rotation=RotationMatrix.identity(), translation=(99.0, 0.0, 0.0))
    with pytest.raises(ValueError, match="Conflicting cycle"):
        fg.register_transformation(t_ac_bad)

    # Free vector vs point transformation
    pt = EngineeringVector.create((1.0, 0.0, 0.0), "m", reference_frame="A", category=VectorCategory.SPATIAL_POINT)
    fv = EngineeringVector.create((1.0, 0.0, 0.0), "m", reference_frame="A", category=VectorCategory.FREE_VECTOR)
    resolved = fg.resolve_transformation("A", "C")
    assert np.allclose(resolved.transform(fv).components, (0.0, 1.0, 0.0), atol=1e-12)
    assert np.allclose(resolved.transform(pt).components, (1.0, 3.0, 0.0), atol=1e-12)


def test_covariance_scale_invariance_and_analytical_uncertainty() -> None:
    # Indefinite 2x2 matrix at 1e-12 scale must be rejected regardless of unit!
    indef = [[1e-12, 1e-11], [1e-11, 1e-12]]
    with pytest.raises(ValueError, match="positive semidefinite"):
        CovarianceMatrix(variable_names=("x", "y"), units=("m", "m"), matrix=indef)

    # Independent u=3,4 -> 5
    u1 = UncertainQuantity.create(Quantity(10.0, "m", kind="length"), 3.0)
    u2 = UncertainQuantity.create(Quantity(20.0, "m", kind="length"), 4.0)
    res_ind = propagate_first_order({"x1": u1, "x2": u2}, lambda m: m["x1"] + m["x2"])
    assert math.isclose(res_ind.output.standard_uncertainty.value, 5.0, rel_tol=1e-9)

    # Correlation 0.5 with u=3,4 -> sqrt(37)
    corr = CorrelationMatrix(variable_names=("x1", "x2"), matrix=[[1.0, 0.5], [0.5, 1.0]])
    cov = corr.to_covariance_matrix((3.0, 4.0), ("m", "m"))
    res_corr = propagate_first_order({"x1": u1, "x2": u2}, lambda m: m["x1"] + m["x2"], covariance=cov)
    assert math.isclose(res_corr.output.standard_uncertainty.value, math.sqrt(37.0), rel_tol=1e-9)

    # Fully correlated subtraction with equal std -> 0
    corr1 = CorrelationMatrix(variable_names=("x1", "x2"), matrix=[[1.0, 1.0], [1.0, 1.0]])
    cov1 = corr1.to_covariance_matrix((3.0, 3.0), ("m", "m"))
    res_sub = propagate_first_order(
        {
            "x1": UncertainQuantity.create(Quantity(10.0, "m", kind="length"), 3.0),
            "x2": UncertainQuantity.create(Quantity(5.0, "m", kind="length"), 3.0),
        },
        lambda m: m["x1"] - m["x2"],
        covariance=cov1,
    )
    assert math.isclose(res_sub.output.standard_uncertainty.value, 0.0, abs_tol=1e-9)


def test_affine_temperature_uncertainty_and_monte_carlo_y_x2() -> None:
    # First-order propagation outputting degC must express StandardUncertainty in delta_degC
    t_in = UncertainQuantity.create(
        Quantity(20.0, "degC", kind="thermodynamic_temperature"),
        Quantity(2.0, "delta_degC", kind="temperature_difference"),
    )
    res_t = propagate_first_order({"T": t_in}, lambda m: m["T"])
    assert res_t.output.standard_uncertainty.unit == "delta_degC"
    assert math.isclose(res_t.output.standard_uncertainty.value, 2.0, rel_tol=1e-9)

    # Monte Carlo: X ~ N(mu=3, sigma=2), Y = X^2 -> E[Y] = 13, Var[Y] = 4*9*4 + 2*16 = 176
    dist = DistributionSpecification(
        distribution_type=DistributionType.NORMAL,
        parameters={"mean": 3.0, "std": 2.0},
        unit="m",
    )
    uq_x = UncertainQuantity.create(Quantity(3.0, "m", kind="length"), 2.0, distribution=dist)
    mc = propagate_monte_carlo({"x": uq_x}, lambda m: m["x"] ** 2, num_samples=40_000, seed=12345)
    assert math.isclose(mc.summary.mean, 13.0, rel_tol=0.03)
    assert math.isclose(mc.summary.sample_variance, 176.0, rel_tol=0.06)


def test_symbolic_and_buckingham_pi_benchmarks() -> None:
    analyzer = SymbolicDimensionAnalyzer()
    syms = {
        "F": DimensionedSymbol.create("F", DimensionVector(M=1, L=1, T=-2)),
        "m": DimensionedSymbol.create("m", DimensionVector(M=1)),
        "a": DimensionedSymbol.create("a", DimensionVector(L=1, T=-2)),
        "E": DimensionedSymbol.create("E", DimensionVector(M=1, L=2, T=-2)),
        "V": DimensionedSymbol.create("V", DimensionVector(L=1, T=-1)),
        "P": DimensionedSymbol.create("P", DimensionVector(M=1, L=-1, T=-2)),
    }
    assert analyzer.validate_equation("F = m * a", syms).is_dimensionally_consistent is True
    assert analyzer.validate_equation("E = 0.5 * m * V**2", syms).is_dimensionally_consistent is True
    assert analyzer.validate_equation("P + V", syms).is_dimensionally_consistent is False

    # Weber number: rho, V, L, sigma (surface tension M T^-2) -> 1 Pi group
    we_vars = [
        DimensionedSymbol.create("rho", DimensionVector(M=1, L=-3)),
        DimensionedSymbol.create("V", DimensionVector(L=1, T=-1)),
        DimensionedSymbol.create("L", DimensionVector(L=1)),
        DimensionedSymbol.create("sigma", DimensionVector(M=1, T=-2)),
    ]
    rep = compute_buckingham_pi(we_vars, repeating_variables=["rho", "V", "L"])
    assert rep.null_space_dimension == 1
    assert rep.pi_groups[0].is_dimensionless is True

    # Material physics: isotropic elasticity consistency
    mat = MaterialPropertySet(
        material=Material(
            material_id="al-6061",
            name="Al 6061-T6",
            constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
        ),
        properties={
            "youngs_modulus": MaterialProperty.from_quantity(
                property_id="youngs_modulus",
                quantity=Quantity(68.9, "GPa", kind="youngs_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
            "poissons_ratio": MaterialProperty.from_quantity(
                property_id="poissons_ratio",
                quantity=Quantity(0.33, "dimensionless", kind="poissons_ratio"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
            "shear_modulus": MaterialProperty.from_quantity(
                property_id="shear_modulus",
                quantity=Quantity(68.9 / (2 * 1.33), "GPa", kind="shear_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
            "bulk_modulus": MaterialProperty.from_quantity(
                property_id="bulk_modulus",
                quantity=Quantity(68.9 / (3 * (1 - 0.66)), "GPa", kind="bulk_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
        },
    )
    assert mat.validate_consistency().is_valid is True
