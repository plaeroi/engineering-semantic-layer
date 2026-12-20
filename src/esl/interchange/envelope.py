"""Versioned EngineeringEnvelope for cross-application and cross-language interchange."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from esl.core.diagnostics import (
    DiagnosticCode,
    Severity,
    ValidationIssue,
    ValidationOutcome,
    ValidationReport,
)
from esl.interchange.registry import SchemaRegistry, default_schema_registry
from esl.provenance.records import ProvenanceRecord
from esl.version import ESL_PHASE5_SCHEMA_VERSION


class SourceApplication(BaseModel):
    """Metadata identifying the originating engineering application."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    version: str | None = None
    vendor: str | None = None


class EngineeringEnvelope(BaseModel):
    """Versioned interchange envelope wrapping a typed ESL engineering payload."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    envelope_version: Literal["0.5.0"] = ESL_PHASE5_SCHEMA_VERSION
    payload_schema_id: str
    payload_schema_version: str
    source_application: SourceApplication
    domain: str = "general"
    assumptions: tuple[str, ...] = ()
    reference_conditions: dict[str, Any] = Field(default_factory=dict)
    reference_frame: str | None = None
    provenance: ProvenanceRecord | None = None
    payload: dict[str, Any]


def pack_envelope(
    model: BaseModel,
    *,
    payload_schema_id: str,
    payload_schema_version: str,
    source_application: SourceApplication,
    domain: str = "general",
    assumptions: tuple[str, ...] = (),
    reference_conditions: dict[str, Any] | None = None,
    reference_frame: str | None = None,
    provenance: ProvenanceRecord | None = None,
) -> EngineeringEnvelope:
    """Wrap a validated Pydantic ESL contract into an EngineeringEnvelope."""
    return EngineeringEnvelope(
        payload_schema_id=payload_schema_id,
        payload_schema_version=payload_schema_version,
        source_application=source_application,
        domain=domain,
        assumptions=assumptions,
        reference_conditions=dict(reference_conditions) if reference_conditions else {},
        reference_frame=reference_frame,
        provenance=provenance,
        payload=model.model_dump(mode="json"),
    )


def validate_envelope(
    envelope: EngineeringEnvelope,
    *,
    registry: SchemaRegistry | None = None,
) -> ValidationReport:
    """Validate an EngineeringEnvelope and its inner payload against SchemaRegistry."""
    reg = registry if registry is not None else default_schema_registry()
    try:
        reg.deserialize(envelope.payload_schema_id, envelope.payload_schema_version, envelope.payload)
    except Exception as exc:
        return ValidationReport(
            is_valid=False,
            outcome=ValidationOutcome.FAIL,
            profile="interchange",
            issues=(
                ValidationIssue(
                    code=DiagnosticCode.UNSUPPORTED_SCHEMA_VERSION.value,
                    severity=Severity.ERROR,
                    message=str(exc),
                    path="payload",
                ),
            ),
        )
    return ValidationReport(
        is_valid=True,
        outcome=ValidationOutcome.PASS,
        profile="interchange",
    )


def unpack_envelope(
    envelope: EngineeringEnvelope,
    *,
    registry: SchemaRegistry | None = None,
) -> BaseModel:
    """Validate and deserialize the inner payload of an EngineeringEnvelope."""
    reg = registry if registry is not None else default_schema_registry()
    return reg.deserialize(
        envelope.payload_schema_id,
        envelope.payload_schema_version,
        envelope.payload,
    )
