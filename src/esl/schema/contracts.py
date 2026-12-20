"""Pydantic v2 engineering data contracts and JSON Schema export."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from esl.core.diagnostics import (
    SchemaValidationError,
    Severity,
    ValidationIssue,
    ValidationStatus,
)
from esl.core.dimensions import DimensionVector
from esl.core.quantity import Quantity
from esl.core.units import parse_unit
from esl.provenance.records import ProvenanceRecord
from esl.version import ESL_SCHEMA_VERSION


class EngineeringQuantitySchema(BaseModel):
    """Versioned JSON contract for an ESL EngineeringQuantity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.1.0"] = ESL_SCHEMA_VERSION
    value: float = Field(allow_inf_nan=False)
    unit: str
    dimension: dict[str, str]
    quantity_kind: str | None = None
    precision: float | None = Field(default=None, allow_inf_nan=False)
    uncertainty: dict[str, Any] | None = None
    reference_frame: str | None = None
    provenance: ProvenanceRecord
    validation_status: ValidationStatus = ValidationStatus.UNVALIDATED

    @field_validator("value", "precision", mode="before")
    @classmethod
    def _reject_bool_numeric(cls, v: Any) -> Any:
        if isinstance(v, bool):
            raise ValueError("Boolean value is not permitted for a numeric field.")
        return v

    @classmethod
    def from_quantity(cls, quantity: Quantity) -> EngineeringQuantitySchema:
        """Convert a `Quantity` instance into a serializable `EngineeringQuantitySchema`."""
        return cls(
            value=quantity.value,
            unit=quantity.unit,
            dimension=quantity.dimension.to_dict(),
            quantity_kind=quantity.quantity_kind,
            provenance=quantity.provenance,
            validation_status=quantity.validation_status,
        )

    def to_quantity(self) -> Quantity:
        """Reconstruct a `Quantity` from this schema, verifying dimensional consistency."""
        unit_info = parse_unit(self.unit)
        declared_dim = DimensionVector.from_mapping(self.dimension)
        if declared_dim != unit_info.dimension:
            raise SchemaValidationError(
                f"Serialized dimension {declared_dim.format_si()} does not match "
                f"unit '{self.unit}' ({unit_info.dimension.format_si()}).",
                issue=ValidationIssue(
                    code="schema.dimension_unit_mismatch",
                    severity=Severity.ERROR,
                    message=(
                        f"Serialized dimension {declared_dim.format_si()} disagrees with "
                        f"unit '{self.unit}'."
                    ),
                    context={"unit": self.unit, "declared_dimension": self.dimension},
                ),
            )
        return Quantity(
            value=self.value,
            unit=self.unit,
            kind=self.quantity_kind,
            provenance=self.provenance,
            validation_status=self.validation_status,
        )


def export_quantity_json_schema() -> dict[str, Any]:
    """Return the JSON Schema dictionary for `EngineeringQuantitySchema`."""
    return EngineeringQuantitySchema.model_json_schema()


def export_phase2_json_schemas() -> dict[str, dict[str, Any]]:
    """Return versioned JSON Schemas for all Phase 2 v0.2.0 engineering contracts."""
    from esl.boundary_conditions.contracts import BoundaryCondition
    from esl.datasets.contracts import EngineeringDataset
    from esl.materials.models import MaterialPropertySet
    from esl.measurements.contracts import Measurement

    return {
        "material_property_set.v0.2.0": MaterialPropertySet.model_json_schema(),
        "boundary_condition.v0.2.0": BoundaryCondition.model_json_schema(),
        "measurement.v0.2.0": Measurement.model_json_schema(),
        "engineering_dataset.v0.2.0": EngineeringDataset.model_json_schema(),
    }


def export_phase3_json_schemas() -> dict[str, dict[str, Any]]:
    """Return versioned JSON Schemas for all Phase 3 v0.3.0 spatial contracts."""
    from esl.spatial.frames import ReferenceFrame
    from esl.spatial.rotations import EulerAngles, Quaternion, RotationMatrix
    from esl.spatial.tensors import EngineeringTensor
    from esl.spatial.transforms import RigidTransformation
    from esl.spatial.vectors import EngineeringVector

    return {
        "reference_frame.v0.3.0": ReferenceFrame.model_json_schema(),
        "engineering_vector.v0.3.0": EngineeringVector.model_json_schema(),
        "rotation_matrix.v0.3.0": RotationMatrix.model_json_schema(),
        "quaternion.v0.3.0": Quaternion.model_json_schema(),
        "euler_angles.v0.3.0": EulerAngles.model_json_schema(),
        "rigid_transformation.v0.3.0": RigidTransformation.model_json_schema(),
        "engineering_tensor.v0.3.0": EngineeringTensor.model_json_schema(),
    }


def export_phase4_json_schemas() -> dict[str, dict[str, Any]]:
    """Return versioned JSON Schemas for all Phase 4 v0.4.0 contracts."""
    from esl.provenance.graph import ProvenanceGraphSchema
    from esl.simulation.metadata import SimulationMetadata
    from esl.symbolic.buckingham_pi import DimensionalAnalysisReport
    from esl.symbolic.dimensional_analyzer import EquationValidationReport
    from esl.uncertainty.covariance import CorrelationMatrix, CovarianceMatrix
    from esl.uncertainty.models import UncertainQuantity, UncertaintyBudget
    from esl.uncertainty.monte_carlo import MonteCarloResult
    from esl.uncertainty.propagation import PropagationResult

    return {
        "uncertain_quantity.v0.4.0": UncertainQuantity.model_json_schema(),
        "covariance_matrix.v0.4.0": CovarianceMatrix.model_json_schema(),
        "correlation_matrix.v0.4.0": CorrelationMatrix.model_json_schema(),
        "uncertainty_budget.v0.4.0": UncertaintyBudget.model_json_schema(),
        "propagation_result.v0.4.0": PropagationResult.model_json_schema(),
        "monte_carlo_result.v0.4.0": MonteCarloResult.model_json_schema(),
        "equation_validation_report.v0.4.0": EquationValidationReport.model_json_schema(),
        "dimensional_analysis_report.v0.4.0": DimensionalAnalysisReport.model_json_schema(),
        "simulation_metadata.v0.4.0": SimulationMetadata.model_json_schema(),
        "provenance_graph.v0.4.0": ProvenanceGraphSchema.model_json_schema(),
    }


def export_phase5_json_schemas() -> dict[str, dict[str, Any]]:
    """Return versioned JSON Schemas for Phase 5 v0.5.0 interchange contracts."""
    from esl.adapters.domain_interchange import (
        AerodynamicPolarContract,
        CADCAEInterchangeContract,
    )
    from esl.interchange.envelope import EngineeringEnvelope

    return {
        "engineering_envelope.v0.5.0": EngineeringEnvelope.model_json_schema(),
        "aerodynamic_polar.v0.5.0": AerodynamicPolarContract.model_json_schema(),
        "cad_cae_interchange.v0.5.0": CADCAEInterchangeContract.model_json_schema(),
    }
