"""Structured engineering dataset representation and schema validation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from esl.core.quantity import Quantity
from esl.provenance.records import ProvenanceRecord
from esl.schema.contracts import EngineeringQuantitySchema
from esl.version import ESL_PHASE2_SCHEMA_VERSION


class EngineeringDataset(BaseModel):
    """Lightweight immutable dataset contract holding named engineering quantities."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.2.0"] = ESL_PHASE2_SCHEMA_VERSION
    dataset_id: str
    description: str = ""
    fields: dict[str, EngineeringQuantitySchema] = Field(default_factory=dict)
    conditions: dict[str, Any] = Field(default_factory=dict)
    source_metadata: dict[str, str] = Field(default_factory=dict)
    provenance: ProvenanceRecord | None = None

    @classmethod
    def from_quantities(
        cls,
        *,
        dataset_id: str,
        fields: Mapping[str, Quantity],
        description: str = "",
        conditions: Mapping[str, Any] | None = None,
        source_metadata: Mapping[str, str] | None = None,
        provenance: ProvenanceRecord | None = None,
    ) -> EngineeringDataset:
        """Build an EngineeringDataset from live `Quantity` instances."""
        return cls(
            dataset_id=dataset_id,
            description=description,
            fields={k: EngineeringQuantitySchema.from_quantity(v) for k, v in fields.items()},
            conditions=dict(conditions) if conditions is not None else {},
            source_metadata=dict(source_metadata) if source_metadata is not None else {},
            provenance=provenance,
        )

    def get_quantity(self, field_name: str) -> Quantity:
        """Reconstruct and return the `Quantity` for `field_name`."""
        return self.fields[field_name].to_quantity()
