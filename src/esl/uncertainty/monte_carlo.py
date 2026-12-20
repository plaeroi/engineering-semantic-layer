"""Reproducible, bounded Monte Carlo uncertainty propagation and summary statistics."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict
from scipy import stats as scipy_stats  # type: ignore[import-untyped]

from esl.core.quantity import Quantity
from esl.uncertainty.covariance import CovarianceMatrix
from esl.uncertainty.models import UncertainQuantity
from esl.version import ESL_PHASE4_SCHEMA_VERSION


class InvalidSamplePolicy(StrEnum):
    """Policy for handling non-finite or failing model evaluations in Monte Carlo."""

    RAISE = "raise"
    RECORD_AND_EXCLUDE = "record_and_exclude"


class StatisticalSummary(BaseModel):
    """Sample statistics for a propagated scalar output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    sample_count: int
    mean: float
    sample_std: float
    sample_variance: float
    median: float
    q025: float
    q975: float
    minimum: float
    maximum: float
    skewness: float | None = None
    excess_kurtosis: float | None = None
    unit: str


class MonteCarloResult(BaseModel):
    """Result of reproducible Monte Carlo uncertainty propagation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    output_name: str
    output_unit: str
    requested_samples: int
    valid_samples: int
    invalid_samples: int
    seed: int
    invalid_sample_policy: InvalidSamplePolicy
    summary: StatisticalSummary
    assumptions: tuple[str, ...]


def summarize_samples(samples: np.ndarray, *, unit: str) -> StatisticalSummary:
    """Compute sample statistics (ddof=1) on a 1D array of finite scalar values."""
    arr = np.asarray(samples, dtype=np.float64)
    if arr.ndim != 1 or arr.size < 2:
        raise ValueError("At least 2 valid samples are required for sample statistics.")
    if not np.all(np.isfinite(arr)):
        raise ValueError("Samples contain non-finite values.")

    mean = float(np.mean(arr))
    var = float(np.var(arr, ddof=1))
    std = math.sqrt(max(0.0, var))
    med = float(np.median(arr))
    q025, q975 = (float(x) for x in np.quantile(arr, [0.025, 0.975]))
    minimum = float(np.min(arr))
    maximum = float(np.max(arr))

    if std == 0.0:
        skew: float | None = None
        kurt: float | None = None
    else:
        skew = float(scipy_stats.skew(arr, bias=False))
        kurt = float(scipy_stats.kurtosis(arr, fisher=True, bias=False))

    return StatisticalSummary(
        sample_count=int(arr.size),
        mean=mean,
        sample_std=std,
        sample_variance=var,
        median=med,
        q025=q025,
        q975=q975,
        minimum=minimum,
        maximum=maximum,
        skewness=skew,
        excess_kurtosis=kurt,
        unit=unit,
    )


def propagate_monte_carlo(
    inputs: Mapping[str, UncertainQuantity],
    model: Callable[[Mapping[str, Quantity]], Quantity],
    *,
    num_samples: int = 5_000,
    seed: int = 42,
    covariance: CovarianceMatrix | None = None,
    invalid_policy: InvalidSamplePolicy = InvalidSamplePolicy.RAISE,
    output_name: str = "y",
    max_samples: int = 200_000,
) -> MonteCarloResult:
    """Propagate input distributions using a seeded local NumPy Generator."""
    if not inputs:
        raise ValueError("inputs mapping must be non-empty.")
    if num_samples < 2 or num_samples > max_samples:
        raise ValueError(f"num_samples must be in [2, {max_samples}], got {num_samples}.")

    rng = np.random.default_rng(seed)
    var_names = tuple(inputs.keys())
    nominal_map = {name: uq.nominal_quantity() for name, uq in inputs.items()}
    nominal_out = model(nominal_map)
    target_unit = nominal_out.unit

    assumptions: list[str] = [
        f"Seeded local numpy.random.Generator (PCG64) with seed={seed}.",
        "Empirical quantiles [0.025, 0.975] represent sample coverage, not parametric confidence intervals.",
    ]

    if covariance is not None:
        if covariance.variable_names != var_names:
            raise ValueError("Covariance variable_names must match inputs keys.")
        input_units = [nominal_map[name].unit for name in var_names]
        norm_cov = covariance.normalize_to_units(input_units)
        means = np.array([nominal_map[name].value for name in var_names], dtype=np.float64)
        drawn = rng.multivariate_normal(mean=means, cov=norm_cov.to_numpy(), size=num_samples)
        sample_columns = {name: drawn[:, idx] for idx, name in enumerate(var_names)}
        assumptions.append("Correlated inputs sampled from multivariate normal distribution.")
    else:
        sample_columns = {}
        for name, uq in inputs.items():
            q_nom = nominal_map[name]
            if uq.distribution is not None:
                raw_col = uq.distribution.sample(rng, num_samples)
                if uq.distribution.unit != q_nom.unit:
                    from esl.core.units import convert_value, parse_unit

                    if parse_unit(q_nom.unit).is_offset:
                        offset = convert_value(0.0, uq.distribution.unit, q_nom.unit)[0]
                        slope = convert_value(1.0, uq.distribution.unit, q_nom.unit)[0] - offset
                        raw_col = raw_col * slope + offset
                    else:
                        scale = convert_value(1.0, uq.distribution.unit, q_nom.unit)[0]
                        raw_col = raw_col * scale
                sample_columns[name] = raw_col
            elif uq.standard_uncertainty.value == 0.0:
                sample_columns[name] = np.full(num_samples, q_nom.value, dtype=np.float64)
            else:
                raise ValueError(
                    f"Input '{name}' has non-zero uncertainty without an explicit DistributionSpecification. "
                    "ESL does not silently infer a distribution from standard uncertainty alone."
                )

    valid_outputs: list[float] = []
    invalid_count = 0

    for i in range(num_samples):
        try:
            sample_inputs = {
                name: Quantity(float(sample_columns[name][i]), nominal_map[name].unit, kind=nominal_map[name].quantity_kind)
                for name in var_names
            }
            out_q = model(sample_inputs).to(target_unit)
            if not math.isfinite(out_q.value):
                raise ValueError("Non-finite model output.")
            valid_outputs.append(out_q.value)
        except Exception as exc:
            if invalid_policy == InvalidSamplePolicy.RAISE:
                raise ValueError(f"Monte Carlo sample {i} failed: {exc}") from exc
            invalid_count += 1

    if len(valid_outputs) < 2:
        raise ValueError("Fewer than 2 valid Monte Carlo samples remained after evaluation.")

    summary = summarize_samples(np.array(valid_outputs, dtype=np.float64), unit=target_unit)
    return MonteCarloResult(
        output_name=output_name,
        output_unit=target_unit,
        requested_samples=num_samples,
        valid_samples=len(valid_outputs),
        invalid_samples=invalid_count,
        seed=seed,
        invalid_sample_policy=invalid_policy,
        summary=summary,
        assumptions=tuple(assumptions),
    )
