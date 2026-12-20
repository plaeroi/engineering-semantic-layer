"""Structured diagnostics, validation reports, and typed ESL exceptions."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from esl.version import ESL_SCHEMA_VERSION


class Severity(StrEnum):
    """Severity level for a validation or compatibility issue."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class ValidationOutcome(StrEnum):
    """Outcome of evaluating a physical rule or validation profile."""

    PASS = "pass"
    FAIL = "fail"
    NOT_APPLICABLE = "not_applicable"
    INSUFFICIENT_CONTEXT = "insufficient_context"


class DiagnosticCode(StrEnum):
    """Canonical diagnostic codes across ESL modules."""

    DIMENSION_MISMATCH = "DIMENSION_MISMATCH"
    QUANTITY_KIND_MISMATCH = "QUANTITY_KIND_MISMATCH"
    UNIT_CONVERSION_REQUIRED = "UNIT_CONVERSION_REQUIRED"
    REFERENCE_PRESSURE_REQUIRED = "REFERENCE_PRESSURE_REQUIRED"
    REFERENCE_FRAME_MISMATCH = "REFERENCE_FRAME_MISMATCH"
    MISSING_PHYSICAL_CONTEXT = "MISSING_PHYSICAL_CONTEXT"
    MATERIAL_MODEL_INCOMPATIBLE = "MATERIAL_MODEL_INCOMPATIBLE"
    MATERIAL_PROPERTY_INCONSISTENT = "MATERIAL_PROPERTY_INCONSISTENT"
    BOUNDARY_CONDITION_INVALID = "BOUNDARY_CONDITION_INVALID"
    UNSUPPORTED_SCHEMA_VERSION = "UNSUPPORTED_SCHEMA_VERSION"


class ValidationStatus(StrEnum):
    """Validation lifecycle status of an engineering quantity."""

    VALID = "valid"
    INVALID = "invalid"
    UNVALIDATED = "unvalidated"


class ValidationIssue(BaseModel):
    """Machine-readable diagnostic describing a physical, dimensional, or semantic issue."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: Severity
    message: str
    assumptions: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    path: str | None = None
    expected_condition: str | None = None
    actual_condition: str | None = None
    suggested_action: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class ValidationReport(BaseModel):
    """Structured report returned by ESL physical and schema validators."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = ESL_SCHEMA_VERSION
    is_valid: bool
    outcome: ValidationOutcome = ValidationOutcome.PASS
    profile: str = "general"
    issues: tuple[ValidationIssue, ...] = ()
    validated_at_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ESLError(Exception):
    """Base exception for all Engineering Semantic Layer errors."""

    def __init__(self, message: str, *, issue: ValidationIssue | None = None) -> None:
        super().__init__(message)
        self.issue = issue


class DimensionalMismatchError(ESLError):
    """Raised when an operation attempts to combine incompatible physical dimensions."""


class QuantityKindMismatchError(ESLError):
    """Raised when an operation mixes semantically incompatible quantity kinds."""


class UnitConversionError(ESLError):
    """Raised when a unit string is invalid or a conversion is physically undefined."""


class PhysicalConstraintError(ESLError):
    """Raised when a quantity violates a physical domain constraint in strict mode."""


class SchemaValidationError(ESLError):
    """Raised when serialized engineering data fails ESL schema validation."""
