"""Immutable uncertainty representation and probability distribution contracts."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from esl.core.diagnostics import DimensionalMismatchError, UnitConversionError
from esl.core.dimensions import DimensionVector
from esl.core.quantity import Quantity
from esl.core.units import convert_value, parse_unit
from esl.schema.contracts import EngineeringQuantitySchema
from esl.version import ESL_PHASE4_SCHEMA_VERSION


def _check_finite_float(v: Any, *, allow_negative: bool = True) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise TypeError(f"Expected int or float, got {type(v).__name__}.")
    fval = float(v)
    if not math.isfinite(fval):
        raise ValueError(f"Expected finite number, got {v!r}.")
    if not allow_negative and fval < 0.0:
        raise ValueError(f"Expected non-negative number, got {fval}.")
    return fval


class UncertaintySourceType(StrEnum):
    """Classification of uncertainty origin."""

    MEASUREMENT = "measurement"
    NUMERICAL_DISCRETIZATION = "numerical_discretization"
    MODEL_FORM = "model_form"
    PARAMETER = "parameter"
    SAMPLING = "sampling"
    INSTRUMENT_RESOLUTION = "instrument_resolution"


class DistributionType(StrEnum):
    """Supported probability distribution types."""

    NORMAL = "normal"
    UNIFORM = "uniform"
    TRIANGULAR = "triangular"
    LOGNORMAL = "lognormal"
    DETERMINISTIC = "deterministic"


class DistributionSpecification(BaseModel):
    """Validated probability distribution specification."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    distribution_type: DistributionType
    parameters: dict[str, float]
    unit: str
    lognormal_space: Literal["underlying_normal"] | None = None
    assumptions: tuple[str, ...] = ()

    @field_validator("parameters", mode="before")
    @classmethod
    def _validate_params_finite(cls, v: Any) -> dict[str, float]:
        if not isinstance(v, dict):
            raise TypeError("Distribution parameters must be a dict.")
        return {str(k): _check_finite_float(val) for k, val in v.items()}

    @field_validator("unit")
    @classmethod
    def _validate_unit(cls, v: str) -> str:
        info = parse_unit(v)
        if info.is_offset:
            raise UnitConversionError(
                f"Affine/offset unit '{v}' is not supported for distribution specifications; use kelvin or delta units."
            )
        return info.canonical_name

    @model_validator(mode="after")
    def _validate_distribution_params(self) -> DistributionSpecification:
        p = self.parameters
        dt = self.distribution_type
        if dt == DistributionType.NORMAL:
            if "mean" not in p or "std" not in p:
                raise ValueError("NORMAL distribution requires 'mean' and 'std'.")
            if p["std"] < 0.0:
                raise ValueError("NORMAL distribution 'std' must be >= 0.")
        elif dt == DistributionType.UNIFORM:
            if "low" not in p or "high" not in p:
                raise ValueError("UNIFORM distribution requires 'low' and 'high'.")
            if p["low"] > p["high"]:
                raise ValueError("UNIFORM distribution requires low <= high.")
        elif dt == DistributionType.TRIANGULAR:
            if "low" not in p or "mode" not in p or "high" not in p:
                raise ValueError("TRIANGULAR distribution requires 'low', 'mode', and 'high'.")
            if not (p["low"] <= p["mode"] <= p["high"]):
                raise ValueError("TRIANGULAR distribution requires low <= mode <= high.")
        elif dt == DistributionType.LOGNORMAL:
            if "mu" not in p or "sigma" not in p:
                raise ValueError("LOGNORMAL distribution requires 'mu' and 'sigma' (underlying normal parameters).")
            if p["sigma"] < 0.0:
                raise ValueError("LOGNORMAL distribution 'sigma' must be >= 0.")
            if self.lognormal_space is None:
                object.__setattr__(self, "lognormal_space", "underlying_normal")
        elif dt == DistributionType.DETERMINISTIC and "value" not in p:
            raise ValueError("DETERMINISTIC distribution requires 'value'.")
        return self

    def sample(self, rng: np.random.Generator, size: int) -> np.ndarray:
        """Draw `size` samples using a local NumPy Generator."""
        if size <= 0 or size > 5_000_000:
            raise ValueError(f"Sample size must be in [1, 5_000_000], got {size}.")
        p = self.parameters
        dt = self.distribution_type
        if dt == DistributionType.NORMAL:
            return rng.normal(loc=p["mean"], scale=p["std"], size=size)
        if dt == DistributionType.UNIFORM:
            return rng.uniform(low=p["low"], high=p["high"], size=size)
        if dt == DistributionType.TRIANGULAR:
            if p["low"] == p["high"]:
                return np.full(size, p["low"], dtype=np.float64)
            return rng.triangular(left=p["low"], mode=p["mode"], right=p["high"], size=size)
        if dt == DistributionType.LOGNORMAL:
            return rng.lognormal(mean=p["mu"], sigma=p["sigma"], size=size)
        return np.full(size, p["value"], dtype=np.float64)


class StandardUncertainty(BaseModel):
    """Nonnegative absolute standard uncertainty with explicit physical dimension and source type."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float = Field(ge=0.0, allow_inf_nan=False)
    unit: str
    dimension: dict[str, str]
    source_type: UncertaintySourceType = UncertaintySourceType.MEASUREMENT
    source_id: str | None = None
    assumptions: tuple[str, ...] = ()

    @field_validator("value", mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> float:
        return _check_finite_float(v, allow_negative=False)

    @classmethod
    def from_quantity(
        cls,
        quantity: Quantity,
        *,
        source_type: UncertaintySourceType = UncertaintySourceType.MEASUREMENT,
        source_id: str | None = None,
        assumptions: tuple[str, ...] = (),
    ) -> StandardUncertainty:
        u_info = parse_unit(quantity.unit)
        if u_info.is_offset:
            raise UnitConversionError(
                f"Affine unit '{quantity.unit}' cannot represent an uncertainty interval; "
                "use 'kelvin', 'delta_degC', or 'delta_degF'."
            )
        return cls(
            value=_check_finite_float(quantity.value, allow_negative=False),
            unit=u_info.canonical_name,
            dimension=u_info.dimension.to_dict(),
            source_type=source_type,
            source_id=source_id,
            assumptions=assumptions,
        )


class RelativeUncertainty(BaseModel):
    """Dimensionless relative standard uncertainty (u(x) / |x|)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float = Field(ge=0.0, allow_inf_nan=False)
    source_type: UncertaintySourceType = UncertaintySourceType.MEASUREMENT
    assumptions: tuple[str, ...] = ()

    @field_validator("value", mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> float:
        return _check_finite_float(v, allow_negative=False)


class ExpandedUncertainty(BaseModel):
    """Expanded uncertainty U = k * u with explicit coverage factor and assumptions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float = Field(ge=0.0, allow_inf_nan=False)
    unit: str
    coverage_factor: float = Field(gt=0.0, allow_inf_nan=False)
    assumptions: tuple[str, ...] = ()

    @field_validator("value", "coverage_factor", mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> float:
        return _check_finite_float(v, allow_negative=False)


class UncertainQuantity(BaseModel):
    """Immutable engineering quantity paired with its standard uncertainty and optional distribution."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    nominal: EngineeringQuantitySchema
    standard_uncertainty: StandardUncertainty
    distribution: DistributionSpecification | None = None
    assumptions: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _validate_consistency(self) -> UncertainQuantity:
        q = self.nominal.to_quantity()
        u_info = parse_unit(self.standard_uncertainty.unit)
        if u_info.is_offset:
            raise UnitConversionError(
                f"Uncertainty unit '{self.standard_uncertainty.unit}' cannot be an affine temperature."
            )
        if u_info.dimension != q.dimension:
            raise DimensionalMismatchError(
                f"Uncertainty dimension ({u_info.dimension.format_si()}) does not match "
                f"nominal quantity dimension ({q.dimension.format_si()})."
            )
        if DimensionVector.from_mapping(self.standard_uncertainty.dimension) != u_info.dimension:
            raise DimensionalMismatchError("Declared uncertainty dimension disagrees with its unit.")
        if self.distribution is not None:
            d_info = parse_unit(self.distribution.unit)
            if d_info.dimension != q.dimension:
                raise DimensionalMismatchError(
                    f"Distribution dimension ({d_info.dimension.format_si()}) does not match "
                    f"nominal quantity dimension ({q.dimension.format_si()})."
                )
        return self

    @classmethod
    def create(
        cls,
        nominal: Quantity,
        standard_uncertainty: float | Quantity,
        *,
        source_type: UncertaintySourceType = UncertaintySourceType.MEASUREMENT,
        distribution: DistributionSpecification | None = None,
        assumptions: tuple[str, ...] = (),
    ) -> UncertainQuantity:
        """Create an UncertainQuantity from a nominal Quantity and float or Quantity uncertainty."""
        if isinstance(standard_uncertainty, Quantity):
            su = StandardUncertainty.from_quantity(standard_uncertainty, source_type=source_type)
        else:
            u_info = parse_unit(nominal.unit)
            if u_info.is_offset:
                raise UnitConversionError(
                    f"Nominal unit '{nominal.unit}' is affine; pass uncertainty as a Quantity in 'kelvin' or 'delta_degC'."
                )
            su = StandardUncertainty(
                value=_check_finite_float(standard_uncertainty, allow_negative=False),
                unit=u_info.canonical_name,
                dimension=u_info.dimension.to_dict(),
                source_type=source_type,
            )
        return cls(
            nominal=EngineeringQuantitySchema.from_quantity(nominal),
            standard_uncertainty=su,
            distribution=distribution,
            assumptions=assumptions,
        )

    def nominal_quantity(self) -> Quantity:
        return self.nominal.to_quantity()

    def uncertainty_in_unit(self, target_unit: str) -> float:
        """Return the standard uncertainty converted to `target_unit`."""
        return convert_value(self.standard_uncertainty.value, self.standard_uncertainty.unit, target_unit)[0]


class UncertaintyBudgetEntry(BaseModel):
    """Single input contribution row in an uncertainty budget."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    variable_name: str
    sensitivity_coefficient: float = Field(allow_inf_nan=False)
    input_standard_uncertainty: float = Field(ge=0.0, allow_inf_nan=False)
    input_unit: str
    variance_contribution: float | None = Field(default=None, allow_inf_nan=False)


class UncertaintyBudget(BaseModel):
    """Structured uncertainty budget for a propagated output."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    output_name: str
    output_unit: str
    combined_standard_uncertainty: float = Field(ge=0.0, allow_inf_nan=False)
    entries: tuple[UncertaintyBudgetEntry, ...]
    is_correlated: bool
    assumptions: tuple[str, ...] = ()
