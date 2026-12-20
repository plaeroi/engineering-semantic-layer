"""Hypothesis property-based invariants for Phase 4 uncertainty and dimensional reduction."""

from __future__ import annotations

import math

from hypothesis import given
from hypothesis import strategies as st

from esl import (
    CovarianceMatrix,
    DimensionedSymbol,
    Quantity,
    UncertainQuantity,
    compute_buckingham_pi,
    propagate_first_order,
    propagate_monte_carlo,
)
from esl.core.dimensions import DENSITY, DYNAMIC_VISCOSITY, LENGTH, VELOCITY


@given(
    u1=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    u2=st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    a=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    b=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
)
def test_linear_model_analytical_equivalence_and_zero_uncertainty(
    u1: float, u2: float, a: float, b: float
) -> None:
    inputs = {
        "x1": UncertainQuantity.create(Quantity(10.0, "m", kind="length"), u1),
        "x2": UncertainQuantity.create(Quantity(20.0, "m", kind="length"), u2),
    }
    res = propagate_first_order(
        inputs,
        lambda m: a * m["x1"] + b * m["x2"],
        jacobian={"x1": a, "x2": b},
    )
    expected = math.sqrt((a * u1) ** 2 + (b * u2) ** 2)
    assert math.isclose(res.output.standard_uncertainty.value, expected, rel_tol=1e-11, abs_tol=1e-12)


def test_seeded_monte_carlo_reproducibility_and_buckingham_invariance() -> None:
    from esl import DistributionSpecification, DistributionType

    x = UncertainQuantity.create(
        Quantity(5.0, "m", kind="length"),
        0.5,
        distribution=DistributionSpecification(
            distribution_type=DistributionType.NORMAL,
            parameters={"mean": 5.0, "std": 0.5},
            unit="m",
        ),
    )
    r1 = propagate_monte_carlo({"x": x}, lambda m: 2.0 * m["x"], num_samples=500, seed=99)
    r2 = propagate_monte_carlo({"x": x}, lambda m: 2.0 * m["x"], num_samples=500, seed=99)
    assert r1.summary == r2.summary

    # Covariance unit normalization preserves PSD
    cov = CovarianceMatrix(
        variable_names=("a", "b"), units=("m", "m"), matrix=((1.0, 0.5), (0.5, 4.0))
    )
    cov_mm = cov.normalize_to_units(("mm", "mm"))
    assert cov_mm.standard_uncertainties() == (1000.0, 2000.0)

    # Buckingham Pi all groups dimensionless
    pi_rep = compute_buckingham_pi(
        [
            DimensionedSymbol.create("rho", DENSITY),
            DimensionedSymbol.create("V", VELOCITY),
            DimensionedSymbol.create("L", LENGTH),
            DimensionedSymbol.create("mu", DYNAMIC_VISCOSITY),
        ]
    )
    assert all(g.is_dimensionless for g in pi_rep.pi_groups)
