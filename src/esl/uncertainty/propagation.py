"""First-order Taylor-series uncertainty propagation and numerical sensitivity analysis."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from esl.core.quantity import Quantity, _offset_unit_to_delta
from esl.core.units import parse_unit
from esl.provenance.records import ProvenanceEntry, SourceKind
from esl.schema.contracts import EngineeringQuantitySchema
from esl.uncertainty.covariance import CovarianceMatrix
from esl.uncertainty.models import (
    StandardUncertainty,
    UncertainQuantity,
    UncertaintyBudget,
    UncertaintyBudgetEntry,
    UncertaintySourceType,
    _check_finite_float,
)
from esl.version import ESL_PHASE4_SCHEMA_VERSION


class SensitivityMethod(StrEnum):
    """Finite-difference scheme for local Jacobian estimation."""

    CENTRAL = "central"
    FORWARD = "forward"


class PropagationResult(BaseModel):
    """Result of first-order uncertainty propagation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    output: UncertainQuantity
    method: Literal["first_order"] = "first_order"
    sensitivities: dict[str, float]
    budget: UncertaintyBudget
    assumptions: tuple[str, ...]
    warnings: tuple[str, ...] = ()


def estimate_numerical_jacobian(
    model: Callable[[Mapping[str, Quantity]], Quantity],
    inputs: Mapping[str, Quantity],
    *,
    method: SensitivityMethod = SensitivityMethod.CENTRAL,
    rel_step: float = 1e-6,
    abs_step: float = 1e-9,
) -> tuple[Quantity, dict[str, float], tuple[str, ...]]:
    """Estimate local partial derivatives dy/dx_i using scale-aware finite differences."""
    nominal_out = model(inputs)
    if not isinstance(nominal_out, Quantity):
        raise TypeError("Model must return an ESL Quantity.")
    sensitivities: dict[str, float] = {}
    warnings: list[str] = []

    for name, q_in in inputs.items():
        h = max(abs_step, rel_step * abs(q_in.value))
        if q_in.value == 0.0:
            warnings.append(
                f"Input '{name}' has zero nominal value; using abs_step={abs_step} for finite difference."
            )
        if method == SensitivityMethod.CENTRAL:
            plus_inputs = {**inputs, name: Quantity(q_in.value + h, q_in.unit, kind=q_in.quantity_kind)}
            minus_inputs = {**inputs, name: Quantity(q_in.value - h, q_in.unit, kind=q_in.quantity_kind)}
            y_plus = model(plus_inputs).to(nominal_out.unit).value
            y_minus = model(minus_inputs).to(nominal_out.unit).value
            deriv = (y_plus - y_minus) / (2.0 * h)
        else:
            plus_inputs = {**inputs, name: Quantity(q_in.value + h, q_in.unit, kind=q_in.quantity_kind)}
            y_plus = model(plus_inputs).to(nominal_out.unit).value
            deriv = (y_plus - nominal_out.value) / h

        if not math.isfinite(deriv):
            raise ValueError(f"Non-finite numerical derivative for input '{name}': {deriv!r}.")
        sensitivities[name] = float(deriv)

    return nominal_out, sensitivities, tuple(warnings)


def propagate_first_order(
    inputs: Mapping[str, UncertainQuantity],
    model: Callable[[Mapping[str, Quantity]], Quantity],
    *,
    jacobian: Mapping[str, float] | None = None,
    covariance: CovarianceMatrix | None = None,
    output_name: str = "y",
    method: SensitivityMethod = SensitivityMethod.CENTRAL,
) -> PropagationResult:
    """Propagate input uncertainties using first-order Taylor expansion u^2(y) = J Sigma J^T."""
    if not inputs:
        raise ValueError("inputs mapping must be non-empty.")

    var_names = tuple(inputs.keys())
    nominal_inputs = {name: uq.nominal_quantity() for name, uq in inputs.items()}

    if jacobian is not None:
        if set(jacobian.keys()) != set(var_names):
            raise ValueError("Analytical jacobian keys must exactly match inputs keys.")
        nominal_out = model(nominal_inputs)
        sensitivities = {name: _check_finite_float(jacobian[name]) for name in var_names}
        warnings: tuple[str, ...] = ()
    else:
        nominal_out, sensitivities, warnings = estimate_numerical_jacobian(
            model, nominal_inputs, method=method
        )

    j_vec = np.array([sensitivities[name] for name in var_names], dtype=np.float64)
    input_units = [nominal_inputs[name].unit for name in var_names]

    if covariance is not None:
        if covariance.variable_names != var_names:
            raise ValueError(
                f"Covariance variable_names {covariance.variable_names} do not match inputs {var_names}."
            )
        norm_cov = covariance.normalize_to_units(input_units)
        sigma = norm_cov.to_numpy()
        is_correlated = True
        stds = norm_cov.standard_uncertainties()
    else:
        stds = tuple(
            inputs[name].uncertainty_in_unit(
                _offset_unit_to_delta(nominal_inputs[name].unit)
                if parse_unit(nominal_inputs[name].unit).is_offset
                else nominal_inputs[name].unit
            )
            for name in var_names
        )
        sigma = np.diag(np.array([s * s for s in stds], dtype=np.float64))
        is_correlated = False

    var_y = float(j_vec @ sigma @ j_vec.T)
    if var_y < -1e-12 * max(1.0, float(np.sum(np.abs(j_vec)))):
        raise ValueError(f"Propagated variance is significantly negative ({var_y:.3e}).")
    var_y = max(0.0, var_y)
    u_y = math.sqrt(var_y)

    budget_entries = tuple(
        UncertaintyBudgetEntry(
            variable_name=name,
            sensitivity_coefficient=sensitivities[name],
            input_standard_uncertainty=stds[idx],
            input_unit=input_units[idx],
            variance_contribution=(
                None if is_correlated else float((sensitivities[name] * stds[idx]) ** 2)
            ),
        )
        for idx, name in enumerate(var_names)
    )

    out_unc_unit = (
        _offset_unit_to_delta(nominal_out.unit)
        if parse_unit(nominal_out.unit).is_offset
        else nominal_out.unit
    )

    budget = UncertaintyBudget(
        output_name=output_name,
        output_unit=out_unc_unit,
        combined_standard_uncertainty=u_y,
        entries=budget_entries,
        is_correlated=is_correlated,
        assumptions=(
            "First-order local linear Taylor approximation: u^2(y) = J Sigma J^T.",
            "Accuracy degrades for strongly nonlinear functions or large input uncertainties.",
        ),
    )

    out_q = Quantity(
        nominal_out.value,
        nominal_out.unit,
        kind=nominal_out.quantity_kind,
        provenance=nominal_out.provenance.append(
            ProvenanceEntry(
                operation="propagate_first_order",
                to_unit=out_unc_unit,
                to_value=nominal_out.value,
                note=f"u({output_name})={u_y:.6g} {out_unc_unit}",
            ),
            source_kind=SourceKind.DERIVED,
        ),
    )
    out_uq = UncertainQuantity(
        nominal=EngineeringQuantitySchema.from_quantity(out_q),
        standard_uncertainty=StandardUncertainty(
            value=u_y,
            unit=out_unc_unit,
            dimension=nominal_out.dimension.to_dict(),
            source_type=UncertaintySourceType.PARAMETER,
        ),
        assumptions=budget.assumptions,
    )

    return PropagationResult(
        output=out_uq,
        sensitivities=sensitivities,
        budget=budget,
        assumptions=budget.assumptions,
        warnings=warnings,
    )
