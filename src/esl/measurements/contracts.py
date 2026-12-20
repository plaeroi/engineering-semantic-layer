"""Structured experimental measurement data contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from esl.core.diagnostics import SchemaValidationError, Severity, ValidationIssue
from esl.provenance.records import ProvenanceRecord, SourceKind
from esl.schema.contracts import EngineeringQuantitySchema
from esl.version import ESL_PHASE2_SCHEMA_VERSION


def _reject_bool(v: Any) -> Any:
    if isinstance(v, bool):
        raise ValueError("Boolean value is not permitted for a numeric field.")
    return v


class InstrumentMetadata(BaseModel):
    """Metadata describing the measurement instrument."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument_id: str
    name: str
    calibration_reference: str | None = None
    resolution: EngineeringQuantitySchema | None = None


class MeasurementCondition(BaseModel):
    """Environmental conditions recorded during measurement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    temperature: EngineeringQuantitySchema | None = None
    pressure: EngineeringQuantitySchema | None = None
    notes: str | None = None


class DeclaredUncertainty(BaseModel):
    """Declared measurement uncertainty (without propagation in v0.2.0)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    standard_uncertainty: EngineeringQuantitySchema
    coverage_factor: float | None = Field(default=None, allow_inf_nan=False, gt=0.0)
    assumptions: tuple[str, ...] = ()

    @field_validator("coverage_factor", mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> Any:
        return _reject_bool(v)


class Measurement(BaseModel):
    """Experimental measurement contract preserving measurement provenance and uncertainty."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.2.0"] = ESL_PHASE2_SCHEMA_VERSION
    measurement_id: str
    quantity: EngineeringQuantitySchema
    instrument: InstrumentMetadata | None = None
    timestamp_utc: datetime | None = None
    sampling_rate_hz: float | None = Field(default=None, allow_inf_nan=False, gt=0.0)
    condition: MeasurementCondition | None = None
    uncertainty: DeclaredUncertainty | None = None
    source_reference: str | None = None
    provenance: ProvenanceRecord | None = None

    @field_validator("sampling_rate_hz", mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> Any:
        return _reject_bool(v)

    @model_validator(mode="after")
    def _validate_measurement_invariants(self) -> Measurement:
        q = self.quantity.to_quantity()
        if q.provenance.source_kind != SourceKind.MEASUREMENT:
            raise SchemaValidationError(
                f"Measurement '{self.measurement_id}' requires quantity.provenance.source_kind='measurement', "
                f"got '{q.provenance.source_kind.value}'.",
                issue=ValidationIssue(
                    code="measurement.invalid_source_kind",
                    severity=Severity.ERROR,
                    message="Measurement quantity must have source_kind='measurement'.",
                ),
            )
        if self.uncertainty is not None:
            u_q = self.uncertainty.standard_uncertainty.to_quantity()
            if u_q.dimension != q.dimension:
                raise SchemaValidationError(
                    "Declared standard_uncertainty dimension does not match measured quantity dimension.",
                    issue=ValidationIssue(
                        code="measurement.uncertainty_dimension_mismatch",
                        severity=Severity.ERROR,
                        message="Uncertainty dimension must match measured quantity dimension.",
                    ),
                )
            if u_q.value < 0.0:
                raise SchemaValidationError(
                    "Declared standard_uncertainty cannot be negative.",
                    issue=ValidationIssue(
                        code="measurement.negative_uncertainty",
                        severity=Severity.ERROR,
                        message="Standard uncertainty must be non-negative.",
                    ),
                )
        return self


class MeasurementSeries(BaseModel):
    """Ordered immutable series of experimental measurements."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.2.0"] = ESL_PHASE2_SCHEMA_VERSION
    series_id: str
    measurements: tuple[Measurement, ...] = ()
