"""Generic aerodynamic, CAD/CAE, and CFD interchange adapters (non-live, contract-only)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, model_validator

from esl.adapters.sdk import AdapterCapability, AdapterManifest, AdapterResult
from esl.boundary_conditions.contracts import BoundaryCondition, validate_boundary_condition
from esl.core.diagnostics import Severity, ValidationIssue
from esl.core.dimensions import LENGTH
from esl.materials.models import MaterialPropertySet
from esl.schema.contracts import EngineeringQuantitySchema
from esl.simulation.metadata import (
    SimulationDomain,
    SimulationMetadata,
    validate_simulation_metadata,
)
from esl.spatial.frames import ReferenceFrame
from esl.version import ESL_PHASE5_SCHEMA_VERSION


class AerodynamicPolarContract(BaseModel):
    """Generic aerodynamic polar interchange contract (for future Airfoil Studio integration)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.5.0"] = ESL_PHASE5_SCHEMA_VERSION
    airfoil_name: str
    chord: EngineeringQuantitySchema
    reference_area: EngineeringQuantitySchema | None = None
    reynolds_number: EngineeringQuantitySchema
    mach_number: EngineeringQuantitySchema
    alpha_deg: tuple[float, ...]
    cl: tuple[float, ...]
    cd: tuple[float, ...]
    cm: tuple[float, ...] = ()
    is_synthetic_or_interchange_only: Literal[True] = True

    @model_validator(mode="after")
    def _validate_polar(self) -> AerodynamicPolarContract:
        chord_q = self.chord.to_quantity()
        if chord_q.dimension != LENGTH or chord_q.value <= 0.0:
            raise ValueError("chord must be a positive length quantity.")
        re_q = self.reynolds_number.to_quantity()
        if not re_q.dimension.is_dimensionless or re_q.value < 0.0:
            raise ValueError("reynolds_number must be dimensionless and >= 0.")
        ma_q = self.mach_number.to_quantity()
        if not ma_q.dimension.is_dimensionless or ma_q.value < 0.0:
            raise ValueError("mach_number must be dimensionless and >= 0.")
        n = len(self.alpha_deg)
        if n == 0 or len(self.cl) != n or len(self.cd) != n or (self.cm and len(self.cm) != n):
            raise ValueError("Polar arrays alpha_deg, cl, cd (and optional cm) must have equal non-zero length.")
        return self


class AirfoilInterchangeAdapter:
    """Interchange adapter for aerodynamic polars (non-live; no Airfoil Studio API claimed)."""

    manifest = AdapterManifest(
        adapter_id="esl.domain.airfoil_interchange",
        application_name="Generic Aerodynamic / Airfoil Interchange",
        supported_versions=("0.5.0",),
        supported_contracts=("aerodynamic_polar",),
        import_formats=("json",),
        export_formats=("json",),
        capabilities=(AdapterCapability.IMPORT, AdapterCapability.EXPORT, AdapterCapability.VALIDATE),
        assumptions=("Angles of attack are in degrees; chord is positive reference length.",),
        limitations=(
            "Generic interchange contract only; not a live Airfoil Studio connector.",
            "Does not execute aerodynamic solvers.",
        ),
        is_live_integration=False,
    )

    def validate_data(self, data: Any) -> AdapterResult:
        try:
            polar = (
                data
                if isinstance(data, AerodynamicPolarContract)
                else AerodynamicPolarContract.model_validate(data)
            )
            return AdapterResult(success=True, data=polar)
        except Exception as exc:
            return AdapterResult(
                success=False,
                issues=(ValidationIssue(code="adapter.airfoil_invalid", severity=Severity.ERROR, message=str(exc)),),
            )


class CADCAEInterchangeContract(BaseModel):
    """Generic CAD/CAE interchange contract for geometry dimensions, frames, materials, and BCs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.5.0"] = ESL_PHASE5_SCHEMA_VERSION
    target_application: str = "generic_cad_cae"
    geometry_dimensions: dict[str, EngineeringQuantitySchema]
    coordinate_system: ReferenceFrame | None = None
    materials: tuple[MaterialPropertySet, ...] = ()
    boundary_conditions: tuple[BoundaryCondition, ...] = ()


class CADCAEInterchangeAdapter:
    """Generic CAD/CAE metadata adapter (non-live; extension point for FreeCAD/SolidWorks/ANSYS)."""

    manifest = AdapterManifest(
        adapter_id="esl.domain.cad_cae_interchange",
        application_name="Generic CAD/CAE Interchange",
        supported_versions=("0.5.0",),
        supported_contracts=("cad_cae_interchange",),
        import_formats=("json",),
        export_formats=("json",),
        capabilities=(AdapterCapability.IMPORT, AdapterCapability.EXPORT, AdapterCapability.VALIDATE),
        assumptions=("Geometry dimensions, materials, and BCs use ESL unit/frame contracts.",),
        limitations=("Does not parse native STEP/IGES/BREP files or invoke proprietary CAD APIs.",),
        is_live_integration=False,
    )

    def validate_data(self, data: Any) -> AdapterResult:
        try:
            contract = (
                data
                if isinstance(data, CADCAEInterchangeContract)
                else CADCAEInterchangeContract.model_validate(data)
            )
            issues: list[ValidationIssue] = []
            for dim_q in contract.geometry_dimensions.values():
                dim_q.to_quantity()
            for mat in contract.materials:
                issues.extend(mat.validate_consistency().issues)
            for bc in contract.boundary_conditions:
                issues.extend(validate_boundary_condition(bc).issues)
            has_err = any(i.severity == Severity.ERROR for i in issues)
            return AdapterResult(success=not has_err, data=contract, issues=tuple(issues))
        except Exception as exc:
            return AdapterResult(
                success=False,
                issues=(ValidationIssue(code="adapter.cad_cae_invalid", severity=Severity.ERROR, message=str(exc)),),
            )


class CFDInterchangeAdapter:
    """Generic CFD simulation metadata interchange adapter (non-live; no solver execution)."""

    manifest = AdapterManifest(
        adapter_id="esl.domain.cfd_interchange",
        application_name="Generic CFD Metadata Interchange",
        supported_versions=("0.5.0",),
        supported_contracts=("simulation_metadata",),
        import_formats=("json",),
        export_formats=("json",),
        capabilities=(AdapterCapability.IMPORT, AdapterCapability.EXPORT, AdapterCapability.VALIDATE),
        assumptions=("SimulationMetadata represents CFD inputs and boundary conditions.",),
        limitations=("Does not run CFD solvers, verify mesh quality, or certify grid independence.",),
        is_live_integration=False,
    )

    def validate_data(self, data: Any) -> AdapterResult:
        try:
            sim = (
                data
                if isinstance(data, SimulationMetadata)
                else SimulationMetadata.model_validate(data)
            )
            if sim.domain != SimulationDomain.CFD:
                return AdapterResult(
                    success=False,
                    issues=(
                        ValidationIssue(
                            code="adapter.cfd_wrong_domain",
                            severity=Severity.ERROR,
                            message=f"Expected domain='cfd', got '{sim.domain.value}'.",
                        ),
                    ),
                )
            rep = validate_simulation_metadata(sim)
            return AdapterResult(success=rep.is_consistent, data=sim, issues=rep.issues)
        except Exception as exc:
            return AdapterResult(
                success=False,
                issues=(ValidationIssue(code="adapter.cfd_invalid", severity=Severity.ERROR, message=str(exc)),),
            )
