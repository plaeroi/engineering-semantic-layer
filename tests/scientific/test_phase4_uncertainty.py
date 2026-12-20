"""Phase 4 scientific verification tests: Cases A-F (Uncertainty, Covariance, Monte Carlo)."""

from __future__ import annotations

import math

import pytest

from esl import (
    CorrelationMatrix,
    CovarianceMatrix,
    DistributionSpecification,
    DistributionType,
    Quantity,
    UncertainQuantity,
    propagate_first_order,
    propagate_monte_carlo,
)


def test_case_a_independent_uncertainty_propagation() -> None:
    """Case A: y = x1 + x2 with u1=3, u2=4 -> u(y) = 5."""
    inputs = {
        "x1": UncertainQuantity.create(Quantity(10.0, "m", kind="length"), 3.0),
        "x2": UncertainQuantity.create(Quantity(20.0, "m", kind="length"), 4.0),
    }
    res = propagate_first_order(inputs, lambda m: m["x1"] + m["x2"], output_name="y")
    assert math.isclose(res.output.nominal_quantity().value, 30.0, rel_tol=1e-12)
    assert math.isclose(res.output.standard_uncertainty.value, 5.0, rel_tol=1e-9)


def test_case_b_correlated_uncertainty_propagation() -> None:
    """Case B: y = x1 + x2 with u1=3, u2=4, rho=0.5 -> u(y) = sqrt(37)."""
    inputs = {
        "x1": UncertainQuantity.create(Quantity(10.0, "m", kind="length"), 3.0),
        "x2": UncertainQuantity.create(Quantity(20.0, "m", kind="length"), 4.0),
    }
    corr = CorrelationMatrix(variable_names=("x1", "x2"), matrix=((1.0, 0.5), (0.5, 1.0)))
    cov = corr.to_covariance_matrix((3.0, 4.0), ("m", "m"))
    res = propagate_first_order(
        inputs, lambda m: m["x1"] + m["x2"], covariance=cov, output_name="y"
    )
    assert math.isclose(res.output.standard_uncertainty.value, math.sqrt(37.0), rel_tol=1e-9)
    assert res.budget.is_correlated is True


def test_case_c_fully_correlated_cancellation() -> None:
    """Case C: y = x1 - x2 with equal uncertainties and rho=1.0 -> u(y) ~= 0."""
    inputs = {
        "x1": UncertainQuantity.create(Quantity(50.0, "m", kind="length"), 3.0),
        "x2": UncertainQuantity.create(Quantity(40.0, "m", kind="length"), 3.0),
    }
    corr = CorrelationMatrix(variable_names=("x1", "x2"), matrix=((1.0, 1.0), (1.0, 1.0)))
    cov = corr.to_covariance_matrix((3.0, 3.0), ("m", "m"))
    res = propagate_first_order(
        inputs, lambda m: m["x1"] - m["x2"], covariance=cov, output_name="y"
    )
    assert math.isclose(res.output.standard_uncertainty.value, 0.0, abs_tol=1e-9)


def test_case_d_aerospace_lift_uncertainty() -> None:
    """Case D: L = 0.5 * rho * V^2 * S * CL -> L=12250 N, u(L)=980 N for u(V)=2 m/s."""
    inputs = {
        "rho": UncertainQuantity.create(Quantity(1.225, "kg/m^3", kind="density"), 0.0),
        "V": UncertainQuantity.create(Quantity(50.0, "m/s", kind="flight_velocity"), 2.0),
        "S": UncertainQuantity.create(Quantity(10.0, "m^2", kind="area"), 0.0),
        "CL": UncertainQuantity.create(Quantity(0.8, "dimensionless", kind="lift_coefficient"), 0.0),
    }

    def lift_model(m: dict[str, Quantity] | object) -> Quantity:
        assert isinstance(m, dict)
        return 0.5 * m["rho"] * (m["V"] ** 2) * m["S"] * m["CL"]

    res_num = propagate_first_order(inputs, lift_model, output_name="L")
    assert math.isclose(res_num.output.nominal_quantity().value, 12250.0, rel_tol=1e-12)
    assert math.isclose(res_num.output.standard_uncertainty.value, 980.0, rel_tol=1e-6)

    # Analytical sensitivity dL/dV = rho * V * S * CL = 490 N/(m/s)
    res_ana = propagate_first_order(
        inputs,
        lift_model,
        jacobian={"rho": 10000.0, "V": 490.0, "S": 1225.0, "CL": 15312.5},
        output_name="L",
    )
    assert math.isclose(res_ana.output.standard_uncertainty.value, 980.0, rel_tol=1e-12)


def test_case_e_nonlinear_monte_carlo_vs_first_order_limitation() -> None:
    """Case E: Y = X^2 for X ~ N(mu, sigma^2): E[Y]=mu^2+sigma^2, Var(Y)=4*mu^2*sigma^2+2*sigma^4."""
    mu, sigma = 0.0, 2.0
    x_uq = UncertainQuantity.create(
        Quantity(mu, "m", kind="length"),
        sigma,
        distribution=DistributionSpecification(
            distribution_type=DistributionType.NORMAL,
            parameters={"mean": mu, "std": sigma},
            unit="m",
        ),
    )

    # First-order linearization at mu=0 predicts u(Y)=0 (known limitation)
    fo = propagate_first_order({"x": x_uq}, lambda m: m["x"] ** 2, output_name="Y")
    assert math.isclose(fo.output.standard_uncertainty.value, 0.0, abs_tol=1e-9)

    # Monte Carlo captures true nonlinear moments
    mc = propagate_monte_carlo(
        {"x": x_uq},
        lambda m: m["x"] ** 2,
        num_samples=40_000,
        seed=12345,
        output_name="Y",
    )
    expected_mean = mu ** 2 + sigma ** 2  # 4.0
    expected_var = 4 * (mu ** 2) * (sigma ** 2) + 2 * (sigma ** 4)  # 32.0
    assert math.isclose(mc.summary.mean, expected_mean, abs_tol=0.15)
    assert math.isclose(mc.summary.sample_variance, expected_var, rel_tol=0.05)


def test_case_f_covariance_validation() -> None:
    """Case F: Reject invalid covariance/correlation matrices; accept valid singular PSD."""
    # Nonsymmetric
    with pytest.raises(ValueError):
        CovarianceMatrix(
            variable_names=("a", "b"), units=("m", "m"), matrix=((1.0, 0.5), (0.1, 1.0))
        )
    # Negative diagonal
    with pytest.raises(ValueError):
        CovarianceMatrix(
            variable_names=("a", "b"), units=("m", "m"), matrix=((-1.0, 0.0), (0.0, 1.0))
        )
    # Genuinely negative eigenvalue
    with pytest.raises(ValueError):
        CovarianceMatrix(
            variable_names=("a", "b"), units=("m", "m"), matrix=((1.0, 2.0), (2.0, 1.0))
        )
    # Invalid correlation coefficient (> 1)
    with pytest.raises(ValueError):
        CorrelationMatrix(variable_names=("a", "b"), matrix=((1.0, 1.5), (1.5, 1.0)))

    # Valid singular PSD matrix accepted (rank-1)
    psd_singular = CovarianceMatrix(
        variable_names=("a", "b"), units=("m", "m"), matrix=((4.0, 4.0), (4.0, 4.0))
    )
    assert psd_singular.standard_uncertainties() == (2.0, 2.0)
