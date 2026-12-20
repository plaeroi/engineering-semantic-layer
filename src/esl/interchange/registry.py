"""Versioned SchemaRegistry for ESL engineering contracts."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from esl.core.diagnostics import (
    DiagnosticCode,
    SchemaValidationError,
    Severity,
    ValidationIssue,
)


class SchemaRegistry:
    """Registry mapping (schema_id, schema_version) to authoritative Pydantic contracts."""

    def __init__(self) -> None:
        self._schemas: dict[tuple[str, str], type[BaseModel]] = {}

    def register(self, schema_id: str, version: str, model_cls: type[BaseModel]) -> None:
        key = (schema_id, version)
        if key in self._schemas and self._schemas[key] is not model_cls:
            raise SchemaValidationError(
                f"Schema '{schema_id}@{version}' is already registered with a different model."
            )
        self._schemas[key] = model_cls

    def list_schemas(self) -> tuple[tuple[str, str], ...]:
        """Return all registered (schema_id, schema_version) pairs in sorted order."""
        return tuple(sorted(self._schemas.keys()))

    def supported_versions(self, schema_id: str) -> tuple[str, ...]:
        """Return supported versions for `schema_id`."""
        return tuple(sorted(ver for sid, ver in self._schemas if sid == schema_id))

    def get_model(self, schema_id: str, version: str) -> type[BaseModel]:
        model_cls = self._schemas.get((schema_id, version))
        if model_cls is None:
            raise SchemaValidationError(
                f"Unsupported schema '{schema_id}@{version}'.",
                issue=ValidationIssue(
                    code=DiagnosticCode.UNSUPPORTED_SCHEMA_VERSION.value,
                    severity=Severity.ERROR,
                    message=f"Schema '{schema_id}' version '{version}' is not supported.",
                    context={"schema_id": schema_id, "schema_version": version},
                ),
            )
        return model_cls

    def export_json_schema(self, schema_id: str, version: str) -> dict[str, Any]:
        return self.get_model(schema_id, version).model_json_schema()

    def deserialize(self, schema_id: str, version: str, payload: dict[str, Any]) -> BaseModel:
        model_cls = self.get_model(schema_id, version)
        if "schema_version" in payload and payload["schema_version"] != version:
            raise SchemaValidationError(
                f"Payload schema_version '{payload['schema_version']}' does not match '{version}'.",
                issue=ValidationIssue(
                    code=DiagnosticCode.UNSUPPORTED_SCHEMA_VERSION.value,
                    severity=Severity.ERROR,
                    message="Payload schema_version mismatch.",
                ),
            )
        return model_cls.model_validate(payload)


def default_schema_registry() -> SchemaRegistry:
    """Build and return the default ESL SchemaRegistry across v0.1.0-v0.5.0 contracts."""
    from esl.adapters.domain_interchange import (
        AerodynamicPolarContract,
        CADCAEInterchangeContract,
    )
    from esl.boundary_conditions.contracts import BoundaryCondition
    from esl.datasets.contracts import EngineeringDataset
    from esl.interchange.envelope import EngineeringEnvelope
    from esl.materials.models import MaterialPropertySet
    from esl.measurements.contracts import Measurement
    from esl.provenance.graph import ProvenanceGraphSchema
    from esl.schema.contracts import EngineeringQuantitySchema
    from esl.simulation.metadata import SimulationMetadata
    from esl.spatial.frames import ReferenceFrame
    from esl.spatial.rotations import EulerAngles, Quaternion, RotationMatrix
    from esl.spatial.tensors import EngineeringTensor
    from esl.spatial.transforms import RigidTransformation
    from esl.spatial.vectors import EngineeringVector
    from esl.symbolic.buckingham_pi import DimensionalAnalysisReport
    from esl.symbolic.dimensional_analyzer import EquationValidationReport
    from esl.uncertainty.covariance import CorrelationMatrix, CovarianceMatrix
    from esl.uncertainty.models import UncertainQuantity, UncertaintyBudget
    from esl.uncertainty.monte_carlo import MonteCarloResult
    from esl.uncertainty.propagation import PropagationResult

    reg = SchemaRegistry()
    # 0.1.0
    reg.register("engineering_quantity", "0.1.0", EngineeringQuantitySchema)
    # 0.2.0
    reg.register("material_property_set", "0.2.0", MaterialPropertySet)
    reg.register("boundary_condition", "0.2.0", BoundaryCondition)
    reg.register("measurement", "0.2.0", Measurement)
    reg.register("engineering_dataset", "0.2.0", EngineeringDataset)
    # 0.3.0
    reg.register("reference_frame", "0.3.0", ReferenceFrame)
    reg.register("engineering_vector", "0.3.0", EngineeringVector)
    reg.register("rotation_matrix", "0.3.0", RotationMatrix)
    reg.register("quaternion", "0.3.0", Quaternion)
    reg.register("euler_angles", "0.3.0", EulerAngles)
    reg.register("rigid_transformation", "0.3.0", RigidTransformation)
    reg.register("engineering_tensor", "0.3.0", EngineeringTensor)
    # 0.4.0
    reg.register("uncertain_quantity", "0.4.0", UncertainQuantity)
    reg.register("covariance_matrix", "0.4.0", CovarianceMatrix)
    reg.register("correlation_matrix", "0.4.0", CorrelationMatrix)
    reg.register("uncertainty_budget", "0.4.0", UncertaintyBudget)
    reg.register("propagation_result", "0.4.0", PropagationResult)
    reg.register("monte_carlo_result", "0.4.0", MonteCarloResult)
    reg.register("equation_validation_report", "0.4.0", EquationValidationReport)
    reg.register("dimensional_analysis_report", "0.4.0", DimensionalAnalysisReport)
    reg.register("simulation_metadata", "0.4.0", SimulationMetadata)
    reg.register("provenance_graph", "0.4.0", ProvenanceGraphSchema)
    # 0.5.0
    reg.register("engineering_envelope", "0.5.0", EngineeringEnvelope)
    reg.register("aerodynamic_polar", "0.5.0", AerodynamicPolarContract)
    reg.register("cad_cae_interchange", "0.5.0", CADCAEInterchangeContract)
    return reg
