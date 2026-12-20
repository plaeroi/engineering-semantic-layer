"""Transport-neutral, bounded scientific operation catalog for MCP and external gateways."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class SideEffectClass(StrEnum):
    """Side-effect classification for external execution gateways."""

    READ_ONLY = "read_only"
    PURE_COMPUTE = "pure_compute"


class OperationSpec(BaseModel):
    """Declarative specification for a bounded ESL scientific operation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    operation_id: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    assumptions: tuple[str, ...]
    computational_cost: Literal["low", "medium"]
    resource_limits: dict[str, Any]
    side_effect: SideEffectClass


_CATALOG: tuple[OperationSpec, ...] = (
    OperationSpec(
        operation_id="esl.quantities.list",
        description="List registered engineering quantity kinds, optionally filtered by domain.",
        input_schema={"type": "object", "properties": {"domain": {"type": ["string", "null"]}}},
        output_schema={"type": "array", "items": {"type": "string"}},
        assumptions=("Uses built-in ESL quantity-kind registry.",),
        computational_cost="low",
        resource_limits={"max_items": 1000},
        side_effect=SideEffectClass.READ_ONLY,
    ),
    OperationSpec(
        operation_id="esl.units.inspect",
        description="Inspect unit parsing, canonical name, and SI dimension.",
        input_schema={"type": "object", "properties": {"unit": {"type": "string"}}, "required": ["unit"]},
        output_schema={"type": "object"},
        assumptions=("Uses canonical Pint UnitRegistry.",),
        computational_cost="low",
        resource_limits={"max_unit_length": 128},
        side_effect=SideEffectClass.READ_ONLY,
    ),
    OperationSpec(
        operation_id="esl.units.convert",
        description="Convert an ESL Quantity to a target compatible unit.",
        input_schema={
            "type": "object",
            "properties": {"quantity": {"type": "object"}, "target_unit": {"type": "string"}},
            "required": ["quantity", "target_unit"],
        },
        output_schema={"type": "object"},
        assumptions=("Rejects affine/differential temperature mismatches.",),
        computational_cost="low",
        resource_limits={"max_unit_length": 128},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.quantity.validate",
        description="Validate an EngineeringQuantity against a declared ValidationProfile.",
        input_schema={
            "type": "object",
            "properties": {"quantity": {"type": "object"}, "profile": {"type": "string"}},
            "required": ["quantity"],
        },
        output_schema={"type": "object"},
        assumptions=("Domain-scoped rules; missing context yields insufficient_context.",),
        computational_cost="low",
        resource_limits={"max_rules": 100},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.quantity.compare",
        description="Assess compatibility of two ESL quantities via CompatibilityEngine.",
        input_schema={
            "type": "object",
            "properties": {"left": {"type": "object"}, "right": {"type": "object"}},
            "required": ["left", "right"],
        },
        output_schema={"type": "object"},
        assumptions=("Does not mutate input quantities.",),
        computational_cost="low",
        resource_limits={},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.material.validate",
        description="Validate MaterialPropertySet constitutive consistency.",
        input_schema={"type": "object", "properties": {"material_property_set": {"type": "object"}}, "required": ["material_property_set"]},
        output_schema={"type": "object"},
        assumptions=("Isotropic checks apply only to linear_isotropic_elastic.",),
        computational_cost="low",
        resource_limits={"max_properties": 100},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.boundary_condition.validate",
        description="Validate BoundaryCondition dimensional and semantic consistency.",
        input_schema={"type": "object", "properties": {"boundary_condition": {"type": "object"}}, "required": ["boundary_condition"]},
        output_schema={"type": "object"},
        assumptions=("Validates data contracts only; does not execute solvers.",),
        computational_cost="low",
        resource_limits={},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.dataset.compare",
        description="Compare two EngineeringDataset instances using explicit field mapping.",
        input_schema={
            "type": "object",
            "properties": {"source": {"type": "object"}, "target": {"type": "object"}, "field_mapping": {"type": "object"}},
            "required": ["source", "target"],
        },
        output_schema={"type": "object"},
        assumptions=("Explicit field mapping required for differing field names.",),
        computational_cost="low",
        resource_limits={"max_fields": 500},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.frames.inspect",
        description="Validate and inspect a ReferenceFrame contract.",
        input_schema={"type": "object", "properties": {"frame": {"type": "object"}}, "required": ["frame"]},
        output_schema={"type": "object"},
        assumptions=("Cartesian frames only in v0.5.0.",),
        computational_cost="low",
        resource_limits={},
        side_effect=SideEffectClass.READ_ONLY,
    ),
    OperationSpec(
        operation_id="esl.spatial.transform",
        description="Apply a RigidTransformation to an EngineeringVector.",
        input_schema={
            "type": "object",
            "properties": {"transform": {"type": "object"}, "vector": {"type": "object"}},
            "required": ["transform", "vector"],
        },
        output_schema={"type": "object"},
        assumptions=("Proper SE(3) rigid transform; same handedness required.",),
        computational_cost="low",
        resource_limits={},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.simulation.validate",
        description="Validate SimulationMetadata consistency.",
        input_schema={"type": "object", "properties": {"simulation": {"type": "object"}}, "required": ["simulation"]},
        output_schema={"type": "object"},
        assumptions=("Metadata consistency only; does not certify mesh or convergence.",),
        computational_cost="low",
        resource_limits={"max_boundary_conditions": 500},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.symbolic.validate_equation",
        description="Check dimensional balance of a symbolic equation using restricted AST parsing.",
        input_schema={
            "type": "object",
            "properties": {"equation": {"type": "string"}, "symbols": {"type": "object"}},
            "required": ["equation", "symbols"],
        },
        output_schema={"type": "object"},
        assumptions=("Zero eval/exec; bounded AST node count <= 200.",),
        computational_cost="low",
        resource_limits={"max_ast_nodes": 200, "max_expression_length": 1000},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.symbolic.buckingham_pi",
        description="Compute exact rational dimensionless Pi groups from dimensioned variables.",
        input_schema={
            "type": "object",
            "properties": {"variables": {"type": "array"}, "repeating_variables": {"type": "array"}},
            "required": ["variables"],
        },
        output_schema={"type": "object"},
        assumptions=("Exact rational linear algebra over 7 SI dimensions.",),
        computational_cost="medium",
        resource_limits={"max_variables": 32},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
    OperationSpec(
        operation_id="esl.uncertainty.propagate_first_order",
        description="Bounded analytical-Jacobian first-order uncertainty propagation u^2 = J Sigma J^T.",
        input_schema={
            "type": "object",
            "properties": {"inputs": {"type": "object"}, "jacobian": {"type": "object"}},
            "required": ["inputs", "jacobian"],
        },
        output_schema={"type": "object"},
        assumptions=("Analytical Jacobian supplied by caller; no arbitrary Python callables.",),
        computational_cost="low",
        resource_limits={"max_inputs": 64},
        side_effect=SideEffectClass.PURE_COMPUTE,
    ),
)

_CATALOG_MAP: dict[str, OperationSpec] = {op.operation_id: op for op in _CATALOG}


def get_operation_catalog() -> tuple[OperationSpec, ...]:
    """Return all bounded operations in the ESL scientific operation catalog."""
    return _CATALOG


def get_operation_spec(operation_id: str) -> OperationSpec:
    """Return the OperationSpec for `operation_id`."""
    if operation_id not in _CATALOG_MAP:
        raise KeyError(f"Unknown operation_id '{operation_id}'.")
    return _CATALOG_MAP[operation_id]
