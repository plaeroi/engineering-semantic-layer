"""Structured simulation metadata contracts and consistency checks."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from esl.boundary_conditions.contracts import BoundaryCondition, validate_boundary_condition
from esl.core.diagnostics import (
    DiagnosticCode,
    DimensionalMismatchError,
    Severity,
    ValidationIssue,
    ValidationOutcome,
)
from esl.core.dimensions import LENGTH, TIME
from esl.core.units import parse_unit
from esl.materials.models import MaterialPropertySet
from esl.provenance.records import ProvenanceRecord
from esl.schema.contracts import EngineeringQuantitySchema
from esl.version import ESL_PHASE4_SCHEMA_VERSION


def _no_bool(v: Any) -> Any:
    if isinstance(v, bool):
        raise ValueError("Boolean value is not permitted for a numeric field.")
    return v


class SimulationDomain(StrEnum):
    """Supported simulation discipline categories."""

    CFD = "cfd"
    STRUCTURAL = "structural"
    THERMAL = "thermal"
    ELECTROMAGNETIC = "electromagnetic"
    GENERAL = "general"


class SolverMetadata(BaseModel):
    """Solver identification and time-stepping metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    solver_name: str
    solver_version: str
    steady_state: bool = True
    time_step: EngineeringQuantitySchema | None = None


class MeshMetadata(BaseModel):
    """Discretization mesh metadata (does not certify mesh quality)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    spatial_dimension: Literal[1, 2, 3]
    cell_count: int = Field(gt=0)
    length_unit: str = "meter"
    min_cell_size: EngineeringQuantitySchema | None = None

    @field_validator("length_unit")
    @classmethod
    def _validate_length_unit(cls, v: str) -> str:
        info = parse_unit(v)
        if info.dimension != LENGTH:
            raise DimensionalMismatchError(
                f"Mesh length_unit '{v}' must have length dimension, got {info.dimension.format_si()}."
            )
        return info.canonical_name


class NumericalMethodMetadata(BaseModel):
    """Declared numerical discretization and turbulence/constitutive model metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    discretization_scheme: str
    time_integration: str | None = None
    turbulence_model: str | None = None


class ConvergenceMetadata(BaseModel):
    """Solver residual tolerance and convergence status metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    residual_tolerance: float = Field(gt=0.0, allow_inf_nan=False)
    reported_converged: bool = False
    max_iterations: int = Field(gt=0)

    @field_validator("residual_tolerance", mode="before")
    @classmethod
    def _reject_bool_tol(cls, v: Any) -> Any:
        return _no_bool(v)


class InitialConditionMetadata(BaseModel):
    """Initial-condition field definitions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    fields: dict[str, EngineeringQuantitySchema] = Field(default_factory=dict)
    reference_frame: str | None = None


class SimulationMetadata(BaseModel):
    """Versioned simulation metadata contract."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    simulation_id: str
    domain: SimulationDomain
    solver: SolverMetadata
    mesh: MeshMetadata
    numerical_method: NumericalMethodMetadata
    material_properties: MaterialPropertySet | None = None
    boundary_conditions: tuple[BoundaryCondition, ...] = ()
    initial_conditions: InitialConditionMetadata | None = None
    convergence: ConvergenceMetadata | None = None
    reference_frame: str | None = None
    provenance: ProvenanceRecord | None = None


class SimulationValidationReport(BaseModel):
    """Structured report for simulation input/metadata consistency."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    is_consistent: bool
    outcome: ValidationOutcome
    issues: tuple[ValidationIssue, ...] = ()
    assumptions: tuple[str, ...]


def validate_simulation_metadata(sim: SimulationMetadata) -> SimulationValidationReport:
    """Validate unit, semantic, frame, material, and time-step consistency of SimulationMetadata."""
    issues: list[ValidationIssue] = []

    if sim.reference_frame is None:
        issues.append(
            ValidationIssue(
                code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                severity=Severity.WARNING,
                message="Simulation reference_frame is not declared.",
                path="reference_frame",
            )
        )

    # Time-step checks
    if not sim.solver.steady_state:
        if sim.solver.time_step is None:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.ERROR,
                    message="Transient simulation (steady_state=False) requires solver.time_step.",
                    path="solver.time_step",
                )
            )
        else:
            dt_q = sim.solver.time_step.to_quantity()
            if dt_q.dimension != TIME or dt_q.value <= 0.0:
                issues.append(
                    ValidationIssue(
                        code=DiagnosticCode.DIMENSION_MISMATCH.value,
                        severity=Severity.ERROR,
                        message="solver.time_step must be a positive quantity with time dimension.",
                        path="solver.time_step",
                    )
                )

    if sim.mesh.min_cell_size is not None:
        cell_q = sim.mesh.min_cell_size.to_quantity()
        if cell_q.dimension != LENGTH or cell_q.value <= 0.0:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.DIMENSION_MISMATCH.value,
                    severity=Severity.ERROR,
                    message="mesh.min_cell_size must be a positive quantity with length dimension.",
                    path="mesh.min_cell_size",
                )
            )

    # Material properties check
    if sim.material_properties is None:
        if sim.domain in (SimulationDomain.STRUCTURAL, SimulationDomain.CFD):
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message=f"Material properties are not declared for {sim.domain.value} simulation.",
                    path="material_properties",
                )
            )
    else:
        mat_rep = sim.material_properties.validate_consistency()
        issues.extend(mat_rep.issues)

    # Boundary conditions check
    for idx, bc in enumerate(sim.boundary_conditions):
        bc_rep = validate_boundary_condition(bc)
        for issue in bc_rep.issues:
            issues.append(
                ValidationIssue(
                    code=issue.code,
                    severity=issue.severity,
                    message=issue.message,
                    path=f"boundary_conditions[{idx}].{issue.path or ''}".rstrip("."),
                    expected_condition=issue.expected_condition,
                    actual_condition=issue.actual_condition,
                    suggested_action=issue.suggested_action,
                )
            )
        if (
            sim.reference_frame is not None
            and bc.reference_frame is not None
            and bc.reference_frame != sim.reference_frame
        ):
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.REFERENCE_FRAME_MISMATCH.value,
                    severity=Severity.ERROR,
                    message=(
                        f"Boundary condition '{bc.bc_id}' frame '{bc.reference_frame}' "
                        f"differs from simulation frame '{sim.reference_frame}'."
                    ),
                    path=f"boundary_conditions[{idx}].reference_frame",
                )
            )

    if sim.convergence is not None and sim.convergence.reported_converged:
        issues.append(
            ValidationIssue(
                code="simulation.convergence_claim_disclaimer",
                severity=Severity.INFO,
                message=(
                    "Solver reported_converged=True does not certify mesh independence, "
                    "numerical verification, or experimental validation."
                ),
                path="convergence.reported_converged",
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

    sorted_issues = tuple(sorted(issues, key=lambda i: (i.severity.value, i.code, i.path or "")))
    return SimulationValidationReport(
        is_consistent=not has_error and not has_warning,
        outcome=outcome,
        issues=sorted_issues,
        assumptions=(
            "Validates input metadata consistency only; does not execute or certify simulations.",
            "Does not enforce universal CFL thresholds or validate mesh quality.",
        ),
    )
