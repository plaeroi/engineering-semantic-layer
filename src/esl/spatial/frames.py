"""Immutable Cartesian reference frame definitions and metadata."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from esl.core.diagnostics import (
    DimensionalMismatchError,
    Severity,
    ValidationIssue,
)
from esl.core.dimensions import LENGTH
from esl.core.units import parse_unit
from esl.provenance.records import ProvenanceRecord
from esl.version import ESL_PHASE3_SCHEMA_VERSION


class Handedness(StrEnum):
    """Coordinate system handedness."""

    RIGHT_HANDED = "right_handed"
    LEFT_HANDED = "left_handed"


class FrameCategory(StrEnum):
    """Engineering classification of a Cartesian reference frame."""

    GLOBAL = "global"
    LOCAL = "local"
    BODY_FIXED = "body_fixed"
    INERTIAL = "inertial"
    EARTH_FIXED = "earth_fixed"
    GEOMETRY_LOCAL = "geometry_local"


class ReferenceFrame(BaseModel):
    """Immutable definition of an explicit 3D Cartesian reference frame."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    frame_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: FrameCategory
    handedness: Handedness = Handedness.RIGHT_HANDED
    axes: tuple[str, str, str] = ("+X", "+Y", "+Z")
    origin_description: str = "Origin (0, 0, 0)"
    length_unit: str = "meter"
    parent_frame_id: str | None = None
    assumptions: tuple[str, ...] = ()
    provenance: ProvenanceRecord | None = None

    @field_validator("axes")
    @classmethod
    def _validate_axes(cls, v: tuple[str, str, str]) -> tuple[str, str, str]:
        cleaned = tuple(ax.strip() for ax in v)
        if any(not ax for ax in cleaned) or len(set(cleaned)) != 3:
            raise ValueError("ReferenceFrame axes must be 3 distinct non-empty axis labels.")
        return (cleaned[0], cleaned[1], cleaned[2])

    @field_validator("length_unit")
    @classmethod
    def _validate_length_unit(cls, v: str) -> str:
        info = parse_unit(v)
        if info.dimension != LENGTH:
            raise DimensionalMismatchError(
                f"ReferenceFrame length_unit '{v}' must have length dimension, got {info.dimension.format_si()}.",
                issue=ValidationIssue(
                    code="frame.invalid_length_unit",
                    severity=Severity.ERROR,
                    message=f"ReferenceFrame length_unit '{v}' must have length dimension.",
                ),
            )
        return info.canonical_name
