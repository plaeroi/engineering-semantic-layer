"""Immutable provenance records for tracking quantity origin and transformation history."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from esl.version import ESL_VERSION


class SourceKind(StrEnum):
    """Origin classification of an engineering quantity."""

    MEASUREMENT = "measurement"
    SOLVER = "solver"
    DERIVED = "derived"
    ESTIMATED = "estimated"
    AI_GENERATED = "ai_generated"
    USER_INPUT = "user_input"


def _reject_bool(v: Any) -> Any:
    if isinstance(v, bool):
        raise ValueError("Boolean value is not permitted for a numeric field.")
    return v


class ProvenanceEntry(BaseModel):
    """Single immutable audit entry in a quantity's transformation history."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))
    operation: str
    from_unit: str | None = None
    to_unit: str | None = None
    from_value: float | None = Field(default=None, allow_inf_nan=False)
    to_value: float | None = Field(default=None, allow_inf_nan=False)
    software_version: str = ESL_VERSION
    note: str | None = None

    @field_validator("from_value", "to_value", mode="before")
    @classmethod
    def _validate_no_bool(cls, v: Any) -> Any:
        return _reject_bool(v)


class Provenance(BaseModel):
    """User-facing provenance metadata attached when constructing a Quantity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_kind: SourceKind = SourceKind.USER_INPUT
    source_app: str | None = None
    source_dataset: str | None = None
    note: str | None = None


class ProvenanceRecord(BaseModel):
    """Complete immutable provenance record serialized with an EngineeringQuantity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_kind: SourceKind = SourceKind.USER_INPUT
    source_app: str | None = None
    source_dataset: str | None = None
    original_value: float = Field(allow_inf_nan=False)
    original_unit: str
    history: tuple[ProvenanceEntry, ...] = ()

    @field_validator("original_value", mode="before")
    @classmethod
    def _validate_no_bool(cls, v: Any) -> Any:
        return _reject_bool(v)

    def append(
        self,
        entry: ProvenanceEntry,
        *,
        source_kind: SourceKind | None = None,
    ) -> ProvenanceRecord:
        """Return a new ProvenanceRecord with `entry` appended to history."""
        return ProvenanceRecord(
            source_kind=source_kind if source_kind is not None else self.source_kind,
            source_app=self.source_app,
            source_dataset=self.source_dataset,
            original_value=self.original_value,
            original_unit=self.original_unit,
            history=(*self.history, entry),
        )
