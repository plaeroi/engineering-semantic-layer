"""Immutable 3D rigid-body transformations between named Cartesian reference frames.

Convention:
    p_target = R_target_source @ p_source + t_target_source
    v_target = R_target_source @ v_source   (free, direction, displacement, polar, axial)
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, field_validator

from esl.core.diagnostics import (
    DimensionalMismatchError,
    QuantityKindMismatchError,
)
from esl.core.dimensions import LENGTH
from esl.core.units import convert_value, parse_unit
from esl.provenance.records import ProvenanceEntry, ProvenanceRecord, SourceKind
from esl.spatial.rotations import RotationMatrix, _check_finite_float, _validate_matrix3x3
from esl.spatial.vectors import EngineeringVector, VectorCategory
from esl.version import ESL_PHASE3_SCHEMA_VERSION


class RigidTransformation(BaseModel):
    """Immutable proper rigid transformation (SE(3)) from `source_frame` to `target_frame`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    source_frame: str
    target_frame: str
    rotation: RotationMatrix
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    translation_unit: str = "meter"
    provenance: ProvenanceRecord

    @field_validator("translation", mode="before")
    @classmethod
    def _validate_translation(
        cls, v: Sequence[int | float] | np.ndarray
    ) -> tuple[float, float, float]:
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)) or len(v) != 3:
            raise ValueError("Translation must be a 3-element sequence.")
        return (
            _check_finite_float(v[0]),
            _check_finite_float(v[1]),
            _check_finite_float(v[2]),
        )

    @field_validator("translation_unit")
    @classmethod
    def _validate_translation_unit(cls, v: str) -> str:
        info = parse_unit(v)
        if info.dimension != LENGTH:
            raise DimensionalMismatchError(
                f"Translation unit '{v}' must have length dimension, got {info.dimension.format_si()}."
            )
        return info.canonical_name

    @classmethod
    def create(
        cls,
        source_frame: str,
        target_frame: str,
        *,
        rotation: RotationMatrix | None = None,
        translation: Sequence[int | float] = (0.0, 0.0, 0.0),
        translation_unit: str = "meter",
        source_kind: SourceKind = SourceKind.USER_INPUT,
        source_app: str | None = None,
    ) -> RigidTransformation:
        """Construct a validated RigidTransformation."""
        if not source_frame.strip() or not target_frame.strip():
            raise ValueError("source_frame and target_frame must be non-empty.")
        rot = rotation if rotation is not None else RotationMatrix.identity()
        u_info = parse_unit(translation_unit)
        prov = ProvenanceRecord(
            source_kind=source_kind,
            source_app=source_app,
            original_value=math.sqrt(sum(float(c) ** 2 for c in translation)),
            original_unit=u_info.canonical_name,
            history=(
                ProvenanceEntry(
                    operation="create_rigid_transform",
                    to_unit=u_info.canonical_name,
                    note=f"{source_frame} -> {target_frame}",
                ),
            ),
        )
        return cls(
            source_frame=source_frame,
            target_frame=target_frame,
            rotation=rot,
            translation=(float(translation[0]), float(translation[1]), float(translation[2])),
            translation_unit=u_info.canonical_name,
            provenance=prov,
        )

    @classmethod
    def identity(cls, frame_id: str, *, translation_unit: str = "meter") -> RigidTransformation:
        """Return the identity rigid transformation on `frame_id`."""
        return cls.create(frame_id, frame_id, translation_unit=translation_unit)

    def compose(self, other: RigidTransformation) -> RigidTransformation:
        """Compose `self` (B -> C) after `other` (A -> B), returning (A -> C)."""
        if other.target_frame != self.source_frame:
            raise QuantityKindMismatchError(
                f"Cannot compose transforms: other.target_frame='{other.target_frame}' "
                f"!= self.source_frame='{self.source_frame}'."
            )
        r_self = self.rotation.to_numpy()
        r_other = other.rotation.to_numpy()
        t_other_in_self_unit = np.array(
            [convert_value(c, other.translation_unit, self.translation_unit)[0] for c in other.translation],
            dtype=np.float64,
        )
        t_self = np.array(self.translation, dtype=np.float64)
        r_comp = r_self @ r_other
        t_comp = r_self @ t_other_in_self_unit + t_self
        return RigidTransformation(
            source_frame=other.source_frame,
            target_frame=self.target_frame,
            rotation=RotationMatrix(matrix=_validate_matrix3x3(r_comp)),
            translation=(float(t_comp[0]), float(t_comp[1]), float(t_comp[2])),
            translation_unit=self.translation_unit,
            provenance=self.provenance.append(
                ProvenanceEntry(
                    operation="compose_rigid_transform",
                    to_unit=self.translation_unit,
                    note=f"{other.source_frame} -> {other.target_frame} -> {self.target_frame}",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def inverse(self) -> RigidTransformation:
        """Return the inverse rigid transformation (target_frame -> source_frame)."""
        r_inv = self.rotation.to_numpy().T
        t_vec = np.array(self.translation, dtype=np.float64)
        t_inv = -(r_inv @ t_vec)
        return RigidTransformation(
            source_frame=self.target_frame,
            target_frame=self.source_frame,
            rotation=RotationMatrix(matrix=_validate_matrix3x3(r_inv)),
            translation=(float(t_inv[0]), float(t_inv[1]), float(t_inv[2])),
            translation_unit=self.translation_unit,
            provenance=self.provenance.append(
                ProvenanceEntry(
                    operation="invert_rigid_transform",
                    to_unit=self.translation_unit,
                    note=f"{self.target_frame} -> {self.source_frame}",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def to_homogeneous_matrix(self, *, unit: str | None = None) -> np.ndarray:
        """Return a fresh 4x4 float64 homogeneous transformation matrix."""
        target_u = unit if unit is not None else self.translation_unit
        t_vals = [convert_value(c, self.translation_unit, target_u)[0] for c in self.translation]
        mat = np.eye(4, dtype=np.float64)
        mat[:3, :3] = self.rotation.to_numpy()
        mat[:3, 3] = np.array(t_vals, dtype=np.float64)
        return mat

    def transform_point(self, point: EngineeringVector) -> EngineeringVector:
        """Transform a SPATIAL_POINT from `source_frame` to `target_frame`: p' = R p + t."""
        if point.category != VectorCategory.SPATIAL_POINT:
            raise QuantityKindMismatchError(
                f"transform_point requires VectorCategory.SPATIAL_POINT, got '{point.category.value}'."
            )
        if point.reference_frame != self.source_frame:
            raise QuantityKindMismatchError(
                f"Point frame '{point.reference_frame}' does not match transform source_frame '{self.source_frame}'."
            )
        if point.dim_vector != LENGTH:
            raise DimensionalMismatchError(
                f"Spatial point must have length dimension, got {point.dim_vector.format_si()}."
            )
        t_conv = np.array(
            [convert_value(c, self.translation_unit, point.unit)[0] for c in self.translation],
            dtype=np.float64,
        )
        p_out = self.rotation.to_numpy() @ point.to_numpy() + t_conv
        return EngineeringVector(
            components=(float(p_out[0]), float(p_out[1]), float(p_out[2])),
            unit=point.unit,
            dimension=point.dimension,
            quantity_kind=point.quantity_kind,
            reference_frame=self.target_frame,
            category=VectorCategory.SPATIAL_POINT,
            provenance=point.provenance.append(
                ProvenanceEntry(
                    operation="transform_point",
                    to_unit=point.unit,
                    note=f"{self.source_frame} -> {self.target_frame}",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def transform_vector(self, vector: EngineeringVector) -> EngineeringVector:
        """Transform a non-point vector from `source_frame` to `target_frame`: v' = R v."""
        if vector.category == VectorCategory.SPATIAL_POINT:
            raise QuantityKindMismatchError(
                "transform_vector cannot be used on SPATIAL_POINT; use transform_point()."
            )
        if vector.reference_frame != self.source_frame:
            raise QuantityKindMismatchError(
                f"Vector frame '{vector.reference_frame}' does not match transform source_frame '{self.source_frame}'."
            )
        v_out = self.rotation.to_numpy() @ vector.to_numpy()
        return EngineeringVector(
            components=(float(v_out[0]), float(v_out[1]), float(v_out[2])),
            unit=vector.unit,
            dimension=vector.dimension,
            quantity_kind=vector.quantity_kind,
            reference_frame=self.target_frame,
            category=vector.category,
            provenance=vector.provenance.append(
                ProvenanceEntry(
                    operation="transform_vector",
                    to_unit=vector.unit,
                    note=f"{self.source_frame} -> {self.target_frame}",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def transform(self, item: EngineeringVector) -> EngineeringVector:
        """Transform an EngineeringVector, dispatching by VectorCategory."""
        if item.category == VectorCategory.SPATIAL_POINT:
            return self.transform_point(item)
        return self.transform_vector(item)
