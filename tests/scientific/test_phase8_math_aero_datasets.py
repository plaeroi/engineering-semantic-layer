"""Analytical benchmark tests for ESL v0.8.0 math, aerospace, dataset intelligence, and Studio API."""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from esl import (
    Quantity,
    aerodynamic_coefficients,
    cholesky_decompose,
    compare_datasets,
    compute_error_metrics,
    diagnose_matrix_conditioning,
    dynamic_pressure,
    eigen_analysis,
    integrate_callable,
    integrate_samples,
    interpolate_1d,
    isa_atmosphere,
    lu_decompose,
    mach_number,
    qr_decompose,
    reynolds_number,
    solve_linear_system,
    solve_nonlinear_root,
    summarize_dataset,
    svd_decompose,
)
from esl.compatibility.engine import CompatibilityStatus
from esl.core.diagnostics import DimensionalMismatchError
from esl.datasets.contracts import EngineeringDataset
from esl.studio.app import create_studio_app


def test_numerical_diagnostics_and_matrix_decompositions() -> None:
    err = compute_error_metrics(3.14159, math.pi, rel_tol=1e-5)
    assert err.within_tolerance is True
    assert err.abs_error < 1e-5

    # Hilbert 4x4 matrix is famously ill-conditioned (kappa_2 > 1e4)
    hilbert4 = [[1.0 / (i + j + 1) for j in range(4)] for i in range(4)]
    cond = diagnose_matrix_conditioning(hilbert4)
    assert cond.condition_number_2 > 1e4
    assert cond.estimated_precision_loss_digits > 4.0

    # SPD matrix decompositions & linear solve
    spd = [[4.0, 1.0], [1.0, 3.0]]
    rhs = [1.0, 2.0]
    for fn in (lu_decompose, qr_decompose, svd_decompose, cholesky_decompose):
        res = fn(spd)
        assert res.reconstruction_error < 1e-12

    sol = solve_linear_system(spd, rhs)
    assert math.isclose(sol.solution[0], 1.0 / 11.0, rel_tol=1e-12)
    assert math.isclose(sol.solution[1], 7.0 / 11.0, rel_tol=1e-12)
    assert sol.diagnostics.residual_norm_2 is not None
    assert sol.diagnostics.residual_norm_2 < 1e-12

    eig = eigen_analysis(spd)
    assert eig.is_symmetric is True
    assert math.isclose(sum(eig.eigenvalues_real), 7.0, rel_tol=1e-12)  # trace = 4 + 3


def test_interpolation_integration_and_root_solving() -> None:
    xs = [0.0, 1.0, 2.0, 3.0, 4.0]
    ys = [x * x for x in xs]
    interp_lin = interpolate_1d(xs, ys, [1.5], method="linear")
    assert math.isclose(interp_lin.y_interp[0], 2.5, rel_tol=1e-12)

    interp_cub = interpolate_1d(xs, ys, [1.5, 2.5], method="cubic")
    assert math.isclose(interp_cub.y_interp[0], 2.25, rel_tol=1e-12)
    assert math.isclose(interp_cub.y_interp[1], 6.25, rel_tol=1e-12)

    with pytest.raises(ValueError, match="extrapolation"):
        interpolate_1d(xs, ys, [5.0])

    # Simpson integrates quadratic x^2 on [0, 4] -> 64/3 = 21.333333...
    simp = integrate_samples(xs, ys, method="simpson")
    assert math.isclose(simp.integral, 64.0 / 3.0, rel_tol=1e-12)

    quad_res = integrate_callable(math.sin, 0.0, math.pi)
    assert math.isclose(quad_res.integral, 2.0, rel_tol=1e-12)

    root_res = solve_nonlinear_root(lambda x: x * x - 2.0, 1.0, 2.0)
    assert root_res.converged is True
    assert math.isclose(root_res.root, math.sqrt(2.0), rel_tol=1e-12)


def test_aerospace_isa_and_flight_regime_benchmarks() -> None:
    sea = isa_atmosphere(Quantity(0.0, "m", kind="length"))
    assert math.isclose(sea.temperature_k, 288.15, rel_tol=1e-12)
    assert math.isclose(sea.pressure_pa, 101325.0, rel_tol=1e-12)
    assert math.isclose(sea.density_kg_m3, 1.2250, rel_tol=1e-4)
    assert math.isclose(sea.speed_of_sound_m_s, 340.294, rel_tol=1e-4)

    trop = isa_atmosphere(Quantity(11_000.0, "m", kind="length"))
    assert math.isclose(trop.temperature_k, 216.65, rel_tol=1e-12)
    assert math.isclose(trop.pressure_pa, 22632.06, rel_tol=1e-4)

    with pytest.raises(ValueError, match="32000"):
        isa_atmosphere(Quantity(50_000.0, "m", kind="length"))
    with pytest.raises(DimensionalMismatchError):
        isa_atmosphere(Quantity(10.0, "kg", kind="mass"))

    rho = Quantity(sea.density_kg_m3, "kg/m^3", kind="density")
    vel = Quantity(100.0, "m/s", kind="flight_velocity")
    a = Quantity(sea.speed_of_sound_m_s, "m/s", kind="speed_of_sound")
    mu = Quantity(sea.dynamic_viscosity_pa_s, "Pa*s", kind="dynamic_viscosity")
    chord = Quantity(2.0, "m", kind="length")

    m_num = mach_number(vel, a)
    q_inf = dynamic_pressure(rho, vel)
    re = reynolds_number(rho, vel, chord, mu)
    assert math.isclose(m_num.value, 100.0 / sea.speed_of_sound_m_s, rel_tol=1e-12)
    assert math.isclose(q_inf.value, 0.5 * sea.density_kg_m3 * 10000.0, rel_tol=1e-12)
    assert re.value > 1e7

    coeffs = aerodynamic_coefficients(
        q_inf=q_inf,
        ref_area=Quantity(10.0, "m^2", kind="area"),
        lift=Quantity(0.8 * q_inf.value * 10.0, "N", kind="lift_force"),
        drag=Quantity(0.04 * q_inf.value * 10.0, "N", kind="drag_force"),
    )
    assert coeffs.lift_coefficient is not None and math.isclose(coeffs.lift_coefficient, 0.8, rel_tol=1e-12)
    assert coeffs.lift_to_drag is not None and math.isclose(coeffs.lift_to_drag, 20.0, rel_tol=1e-12)


def test_dataset_intelligence_and_v08_studio_endpoints() -> None:
    ds_list = [
        EngineeringDataset.from_quantities(dataset_id="r1", fields={"length": Quantity(1000.0, "mm", kind="length")}),
        EngineeringDataset.from_quantities(dataset_id="r2", fields={"length": Quantity(1.02, "m", kind="length")}),
        EngineeringDataset.from_quantities(dataset_id="r3", fields={"length": Quantity(0.98, "m", kind="length")}),
        EngineeringDataset.from_quantities(dataset_id="r4", fields={"length": Quantity(1.01, "m", kind="length")}),
        EngineeringDataset.from_quantities(dataset_id="r5", fields={"length": Quantity(5.0, "m", kind="length")}),
        EngineeringDataset.from_quantities(dataset_id="r6", fields={}),
    ]
    summary = summarize_dataset(ds_list)
    f = summary.field_summaries["length"]
    assert f.valid_count == 5
    assert f.missing_count == 1
    assert 4 in f.outlier_indices_iqr

    ds_other = [
        EngineeringDataset.from_quantities(dataset_id="b1", fields={"length": Quantity(100.0, "cm", kind="length")}),
    ]
    comp = compare_datasets(ds_list[:1], ds_other)
    assert comp.comparisons["length"].compatibility == CompatibilityStatus.CONVERSION_REQUIRED
    assert math.isclose(comp.comparisons["length"].mean_difference or 0.0, 0.0, abs_tol=1e-12)

    client = TestClient(create_studio_app(session_token=None), base_url="http://127.0.0.1")
    r_solve = client.post("/api/v1/math/linear-solve", json={"matrix": [[4, 1], [1, 3]], "rhs": [1, 2], "decomposition": "cholesky"})
    assert r_solve.status_code == 200
    assert math.isclose(r_solve.json()["solve"]["solution"][0], 1.0 / 11.0, rel_tol=1e-12)

    r_isa = client.post("/api/v1/aerospace/isa", json={"altitude": 10000.0, "altitude_unit": "m", "velocity": 250.0, "lift": 50000.0, "drag": 4000.0})
    assert r_isa.status_code == 200
    assert r_isa.json()["atmosphere"]["layer_name"] == "Troposphere"

    r_calc = client.post("/api/v1/math/calculus", json={"x": [0.0, 1.0, 2.0], "y": [0.0, 1.0, 4.0], "x_query": [1.5], "interp_method": "linear", "integral_method": "simpson"})
    assert r_calc.status_code == 200
    assert math.isclose(r_calc.json()["integration"]["integral"], 8.0 / 3.0, rel_tol=1e-12)

    r_ds = client.post("/api/v1/datasets/analyze", json={"datasets": [d.model_dump(mode="json") for d in ds_list]})
    assert r_ds.status_code == 200
    assert r_ds.json()["field_summaries"]["length"]["missing_count"] == 1
