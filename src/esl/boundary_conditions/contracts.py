"""Structured simulation boundary-condition data contracts."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from esl.core.diagnostics import (
    DiagnosticCode,
    Severity,
    ValidationIssue,
    ValidationOutcome,
    ValidationReport,
)
from esl.provenance.records import ProvenanceRecord
from esl.schema.contracts import EngineeringQuantitySchema
from esl.version import ESL_PHASE2_SCHEMA_VERSION


class BoundaryConditionCategory(StrEnum):
    """Supported simulation boundary-condition categories."""

    PRESCRIBED_VALUE = "prescribed_value"
    PRESCRIBED_FLUX = "prescribed_flux"
    FIXED_TEMPERATURE = "fixed_temperature"
    HEAT_FLUX = "heat_flux"
    STATIC_PRESSURE = "static_pressure"
    VELOCITY_INLET = "velocity_inlet"
    MASS_FLOW_INLET = "mass_flow_inlet"
    WALL = "wall"
    FIXED_DISPLACEMENT = "fixed_displacement"
    APPLIED_LOAD = "applied_load"
    SYMMETRY = "symmetry"
    PERIODIC = "periodic"


_CATEGORY_ALLOWED_KINDS: dict[BoundaryConditionCategory, set[str]] = {
    BoundaryConditionCategory.FIXED_TEMPERATURE: {"thermodynamic_temperature"},
    BoundaryConditionCategory.HEAT_FLUX: {"heat_flux"},
    BoundaryConditionCategory.STATIC_PRESSURE: {
        "static_pressure",
        "absolute_pressure",
        "gauge_pressure",
        "pressure",
    },
    BoundaryConditionCategory.VELOCITY_INLET: {"velocity", "flight_velocity"},
    BoundaryConditionCategory.MASS_FLOW_INLET: {"mass_flow_rate"},
    BoundaryConditionCategory.FIXED_DISPLACEMENT: {"length"},
    BoundaryConditionCategory.APPLIED_LOAD: {
        "force",
        "lift_force",
        "drag_force",
        "thrust",
        "pressure",
        "normal_stress",
        "shear_stress",
    },
}

_VECTOR_CATEGORIES: set[BoundaryConditionCategory] = {
    BoundaryConditionCategory.VELOCITY_INLET,
    BoundaryConditionCategory.FIXED_DISPLACEMENT,
    BoundaryConditionCategory.APPLIED_LOAD,
}


class VectorMetadata(BaseModel):
    """Component and reference-frame metadata for vector-valued boundary conditions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    components: tuple[str, ...]
    reference_frame: str


class BoundaryCondition(BaseModel):
    """Validated engineering data contract for a simulation boundary condition."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.2.0"] = ESL_PHASE2_SCHEMA_VERSION
    bc_id: str
    category: BoundaryConditionCategory
    domain: str
    region_id: str
    quantity: EngineeringQuantitySchema | None = None
    expected_kind: str | None = None
    vector_metadata: VectorMetadata | None = None
    reference_frame: str | None = None
    assumptions: tuple[str, ...] = ()
    provenance: ProvenanceRecord | None = None


def validate_boundary_condition(bc: BoundaryCondition) -> ValidationReport:
    """Validate dimensional, semantic, and vector-metadata consistency of a BoundaryCondition."""
    issues: list[ValidationIssue] = []

    if bc.category in _VECTOR_CATEGORIES and bc.vector_metadata is None:
        issues.append(
            ValidationIssue(
                code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                severity=Severity.WARNING,
                message=(
                    f"Boundary condition '{bc.bc_id}' ({bc.category.value}) is vector-valued "
                    "but lacks explicit vector_metadata (components and reference_frame)."
                ),
                path="vector_metadata",
                suggested_action="Provide VectorMetadata declaring components and reference_frame.",
            )
        )

    allowed_kinds = _CATEGORY_ALLOWED_KINDS.get(bc.category)
    if bc.quantity is not None:
        q = bc.quantity.to_quantity()
        if bc.expected_kind is not None and q.quantity_kind != bc.expected_kind:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.QUANTITY_KIND_MISMATCH.value,
                    severity=Severity.ERROR,
                    message=(
                        f"Boundary condition '{bc.bc_id}' expected kind '{bc.expected_kind}', "
                        f"got '{q.quantity_kind}'."
                    ),
                    path="quantity",
                    expected_condition=bc.expected_kind,
                    actual_condition=str(q.quantity_kind),
                )
            )
        if allowed_kinds is not None:
            if q.quantity_kind is None:
                issues.append(
                    ValidationIssue(
                        code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                        severity=Severity.ERROR,
                        message=(
                            f"Boundary condition '{bc.bc_id}' ({bc.category.value}) requires "
                            f"an explicit quantity_kind in {sorted(allowed_kinds)}."
                        ),
                        path="quantity.quantity_kind",
                    )
                )
            elif q.quantity_kind not in allowed_kinds:
                issues.append(
                    ValidationIssue(
                        code=DiagnosticCode.BOUNDARY_CONDITION_INVALID.value,
                        severity=Severity.ERROR,
                        message=(
                            f"Quantity kind '{q.quantity_kind}' is invalid for boundary condition "
                            f"'{bc.category.value}'; expected one of {sorted(allowed_kinds)}."
                        ),
                        path="quantity",
                        expected_condition=", ".join(sorted(allowed_kinds)),
                        actual_condition=q.quantity_kind,
                    )
                )
    elif allowed_kinds is not None:
        issues.append(
            ValidationIssue(
                code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                severity=Severity.ERROR,
                message=f"Boundary condition '{bc.bc_id}' ({bc.category.value}) requires a quantity.",
                path="quantity",
            )
        )

    has_error = any(i.severity == Severity.ERROR for i in issues)
    has_warning = any(i.severity == Severity.WARNING for i in issues)
    if has_error:
        outcome = ValidationOutcome.FAIL
    elif has_warning:
        outcome = ValidationOutcome.INSUFFICIENT_CONTEXT
    else:
        outcome = ValidationOutcome.PASS

    return ValidationReport(
        is_valid=not has_error and not has_warning,
        outcome=outcome,
        profile="boundary_conditions",
        issues=tuple(issues),
    )
