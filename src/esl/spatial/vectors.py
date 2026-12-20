"""Unit-aware, frame-aware immutable 3D engineering vectors."""

from __future__ import annotations

import math
from collections.abc import Sequence
from enum import StrEnum
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, field_validator

from esl.core.diagnostics import (
    DimensionalMismatchError,
    QuantityKindMismatchError,
    Severity,
    UnitConversionError,
    ValidationIssue,
)
from esl.core.dimensions import DIMENSIONLESS, DimensionVector
from esl.core.quantity import Quantity
from esl.core.quantity_kinds import (
    check_additive_kind_compatibility,
    get_quantity_kind,
    infer_multiplicative_kind,
)
from esl.core.units import combine_units_div, combine_units_mul, convert_value, parse_unit
from esl.provenance.records import ProvenanceEntry, ProvenanceRecord, SourceKind
from esl.version import ESL_PHASE3_SCHEMA_VERSION


class VectorCategory(StrEnum):
    """Geometric and physical classification of a 3D engineering vector."""

    SPATIAL_POINT = "spatial_point"
    FREE_VECTOR = "free_vector"
    DISPLACEMENT = "displacement"
    DIRECTION = "direction"
    POLAR = "polar"
    AXIAL = "axial"


def _validate_vec3(values: Sequence[int | float]) -> tuple[float, float, float]:
    if len(values) != 3:
        raise ValueError(f"Expected 3 vector components, got {len(values)}.")
    out: list[float] = []
    for item in values:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise TypeError(f"Vector components must be int or float, got {type(item).__name__}.")
        fval = float(item)
        if not math.isfinite(fval):
            raise ValueError(f"Vector components must be finite, got {item!r}.")
        out.append(fval)
    return (out[0], out[1], out[2])


class EngineeringVector(BaseModel):
    """Immutable 3D engineering vector with unit, SI dimension, quantity kind, frame, and provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    components: tuple[float, float, float]
    unit: str
    dimension: dict[str, str]
    quantity_kind: str | None = None
    reference_frame: str
    category: VectorCategory = VectorCategory.FREE_VECTOR
    provenance: ProvenanceRecord

    @field_validator("components", mode="before")
    @classmethod
    def _check_components(cls, v: Any) -> tuple[float, float, float]:
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)):
            raise TypeError("Vector components must be a 3-element sequence.")
        return _validate_vec3(v)

    @classmethod
    def create(
        cls,
        components: Sequence[int | float],
        unit: str,
        *,
        reference_frame: str,
        kind: str | None = None,
        category: VectorCategory = VectorCategory.FREE_VECTOR,
        source_kind: SourceKind = SourceKind.USER_INPUT,
        source_app: str | None = None,
    ) -> EngineeringVector:
        """Construct a validated EngineeringVector with automatic unit/dimension checks."""
        if not reference_frame.strip():
            raise ValueError("reference_frame must be a non-empty identifier.")
        vec = _validate_vec3(components)
        u_info = parse_unit(unit)
        if u_info.is_offset:
            raise UnitConversionError(
                f"Affine/offset unit '{unit}' cannot be used for 3D vectors.",
                issue=ValidationIssue(
                    code="vector.offset_unit_forbidden",
                    severity=Severity.ERROR,
                    message=f"Affine/offset unit '{unit}' is invalid for vectors.",
                ),
            )
        if kind is not None:
            spec = get_quantity_kind(kind)
            if spec.dimension != u_info.dimension:
                raise DimensionalMismatchError(
                    f"Unit '{unit}' ({u_info.dimension.format_si()}) does not match "
                    f"quantity kind '{kind}' ({spec.dimension.format_si()}).",
                )
        if category == VectorCategory.DIRECTION and u_info.dimension != DIMENSIONLESS:
            raise DimensionalMismatchError(
                f"Direction vector must be dimensionless, got unit '{unit}' ({u_info.dimension.format_si()})."
            )
        prov = ProvenanceRecord(
            source_kind=source_kind,
            source_app=source_app,
            original_value=math.sqrt(vec[0] ** 2 + vec[1] ** 2 + vec[2] ** 2),
            original_unit=u_info.canonical_name,
            history=(
                ProvenanceEntry(
                    operation="create_vector",
                    to_unit=u_info.canonical_name,
                    note=f"frame={reference_frame}, category={category.value}",
                ),
            ),
        )
        return cls(
            components=vec,
            unit=u_info.canonical_name,
            dimension=u_info.dimension.to_dict(),
            quantity_kind=kind,
            reference_frame=reference_frame,
            category=category,
            provenance=prov,
        )

    @property
    def dim_vector(self) -> DimensionVector:
        return DimensionVector.from_mapping(self.dimension)

    def to_numpy(self) -> np.ndarray:
        """Return a fresh float64 NumPy copy of the 3D components."""
        return np.array(self.components, dtype=np.float64, copy=True)

    def to(self, target_unit: str) -> EngineeringVector:
        """Convert all three vector components to `target_unit`, preserving frame and provenance."""
        converted = tuple(convert_value(c, self.unit, target_unit)[0] for c in self.components)
        dst_info = parse_unit(target_unit)
        return EngineeringVector(
            components=(converted[0], converted[1], converted[2]),
            unit=dst_info.canonical_name,
            dimension=self.dimension,
            quantity_kind=self.quantity_kind,
            reference_frame=self.reference_frame,
            category=self.category,
            provenance=self.provenance.append(
                ProvenanceEntry(
                    operation="convert_vector",
                    from_unit=self.unit,
                    to_unit=dst_info.canonical_name,
                )
            ),
        )

    def magnitude(self) -> Quantity:
        """Return the Euclidean norm as a scalar `Quantity`."""
        mag = float(np.linalg.norm(self.to_numpy()))
        if not math.isfinite(mag):
            raise ValueError("Vector magnitude overflowed to non-finite value.")
        return Quantity(
            mag,
            self.unit,
            kind=self.quantity_kind,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="vector_magnitude", to_unit=self.unit, to_value=mag),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def normalize(self) -> EngineeringVector:
        """Return a unit-length dimensionless DIRECTION vector in the same frame."""
        arr = self.to_numpy()
        mag = float(np.linalg.norm(arr))
        if mag == 0.0 or not math.isfinite(mag):
            raise ValueError("Cannot normalize a zero-length or non-finite vector.")
        unit_arr = arr / mag
        return EngineeringVector(
            components=(float(unit_arr[0]), float(unit_arr[1]), float(unit_arr[2])),
            unit="dimensionless",
            dimension=DIMENSIONLESS.to_dict(),
            quantity_kind=None,
            reference_frame=self.reference_frame,
            category=VectorCategory.DIRECTION,
            provenance=self.provenance.append(
                ProvenanceEntry(
                    operation="normalize_vector",
                    from_unit=self.unit,
                    to_unit="dimensionless",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def _check_binary_compatibility(self, other: EngineeringVector, op: str) -> str | None:
        if self.reference_frame != other.reference_frame:
            raise QuantityKindMismatchError(
                f"Cannot {op} vectors in different reference frames: "
                f"'{self.reference_frame}' vs '{other.reference_frame}'.",
                issue=ValidationIssue(
                    code="vector.frame_mismatch",
                    severity=Severity.ERROR,
                    message=f"Reference frame mismatch for {op}.",
                ),
            )
        if self.dim_vector != other.dim_vector:
            raise DimensionalMismatchError(
                f"Cannot {op} vectors with incompatible dimensions: "
                f"{self.dim_vector.format_si()} vs {other.dim_vector.format_si()}."
            )
        if (
            self.category == VectorCategory.DIRECTION or other.category == VectorCategory.DIRECTION
        ) and self.category != other.category:
            raise QuantityKindMismatchError(
                f"Cannot {op} a direction vector with category '{other.category.value}'."
            )
        if (
            self.category == VectorCategory.SPATIAL_POINT
            and other.category == VectorCategory.SPATIAL_POINT
            and op == "add"
        ):
            raise QuantityKindMismatchError("Adding two spatial points is geometrically invalid.")
        return check_additive_kind_compatibility(self.quantity_kind, other.quantity_kind)

    def __add__(self, other: object) -> EngineeringVector:
        if not isinstance(other, EngineeringVector):
            return NotImplemented
        result_kind = self._check_binary_compatibility(other, "add")
        other_conv = other.to(self.unit)
        res = self.to_numpy() + other_conv.to_numpy()
        out_cat = (
            VectorCategory.SPATIAL_POINT
            if VectorCategory.SPATIAL_POINT in (self.category, other.category)
            else self.category
        )
        return EngineeringVector(
            components=(float(res[0]), float(res[1]), float(res[2])),
            unit=self.unit,
            dimension=self.dimension,
            quantity_kind=result_kind,
            reference_frame=self.reference_frame,
            category=out_cat,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="add_vector", to_unit=self.unit),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def __sub__(self, other: object) -> EngineeringVector:
        if not isinstance(other, EngineeringVector):
            return NotImplemented
        result_kind = self._check_binary_compatibility(other, "subtract")
        other_conv = other.to(self.unit)
        res = self.to_numpy() - other_conv.to_numpy()
        # Point - Point = Displacement
        if (
            self.category == VectorCategory.SPATIAL_POINT
            and other.category == VectorCategory.SPATIAL_POINT
        ):
            out_cat = VectorCategory.DISPLACEMENT
        else:
            out_cat = self.category
        return EngineeringVector(
            components=(float(res[0]), float(res[1]), float(res[2])),
            unit=self.unit,
            dimension=self.dimension,
            quantity_kind=result_kind,
            reference_frame=self.reference_frame,
            category=out_cat,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="subtract_vector", to_unit=self.unit),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def __mul__(self, scalar: object) -> EngineeringVector:
        if isinstance(scalar, bool) or not isinstance(scalar, (int, float)):
            return NotImplemented
        fval = float(scalar)
        if not math.isfinite(fval):
            raise ValueError("Scalar multiplier must be finite.")
        res = self.to_numpy() * fval
        if not np.all(np.isfinite(res)):
            raise ValueError("Vector scaling overflowed to non-finite components.")
        out_cat = (
            VectorCategory.FREE_VECTOR
            if self.category == VectorCategory.DIRECTION
            else self.category
        )
        return EngineeringVector(
            components=(float(res[0]), float(res[1]), float(res[2])),
            unit=self.unit,
            dimension=self.dimension,
            quantity_kind=self.quantity_kind,
            reference_frame=self.reference_frame,
            category=out_cat,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="scale_vector", to_unit=self.unit),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def __rmul__(self, scalar: object) -> EngineeringVector:
        return self.__mul__(scalar)

    def __truediv__(self, scalar: object) -> EngineeringVector:
        if isinstance(scalar, bool) or not isinstance(scalar, (int, float)):
            return NotImplemented
        fval = float(scalar)
        if fval == 0.0:
            raise ZeroDivisionError("Cannot divide vector by zero.")
        return self.__mul__(1.0 / fval)

    def dot(self, other: EngineeringVector) -> Quantity:
        """Compute the Euclidean dot product as a scalar `Quantity`."""
        if self.reference_frame != other.reference_frame:
            raise QuantityKindMismatchError(
                f"Cannot dot vectors in different frames: '{self.reference_frame}' vs '{other.reference_frame}'."
            )
        val = float(np.dot(self.to_numpy(), other.to_numpy()))
        if not math.isfinite(val):
            raise ValueError("Dot product overflowed to non-finite value.")
        u_info = combine_units_mul(self.unit, other.unit)
        result_kind = infer_multiplicative_kind(self.quantity_kind, "mul", other.quantity_kind)
        return Quantity(
            val,
            u_info.canonical_name,
            kind=result_kind,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="dot_product", to_unit=u_info.canonical_name, to_value=val),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def cross(self, other: EngineeringVector) -> EngineeringVector:
        """Compute the right-handed 3D cross product, returning an AXIAL vector."""
        if self.reference_frame != other.reference_frame:
            raise QuantityKindMismatchError(
                f"Cannot cross vectors in different frames: '{self.reference_frame}' vs '{other.reference_frame}'."
            )
        res = np.cross(self.to_numpy(), other.to_numpy())
        if not np.all(np.isfinite(res)):
            raise ValueError("Cross product overflowed to non-finite components.")
        u_info = combine_units_mul(self.unit, other.unit)
        return EngineeringVector(
            components=(float(res[0]), float(res[1]), float(res[2])),
            unit=u_info.canonical_name,
            dimension=u_info.dimension.to_dict(),
            quantity_kind=None,
            reference_frame=self.reference_frame,
            category=VectorCategory.AXIAL,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="cross_product", to_unit=u_info.canonical_name),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def angle_to(self, other: EngineeringVector) -> Quantity:
        """Compute the angle in radians between two non-zero vectors in the same frame."""
        if self.reference_frame != other.reference_frame:
            raise QuantityKindMismatchError(
                f"Cannot compute angle across different frames: '{self.reference_frame}' vs '{other.reference_frame}'."
            )
        a = self.normalize().to_numpy()
        b = other.normalize().to_numpy()
        cos_theta = float(np.clip(np.dot(a, b), -1.0, 1.0))
        angle = math.acos(cos_theta)
        return Quantity(
            angle,
            "radian",
            kind="plane_angle",
            provenance=self.provenance.append(
                ProvenanceEntry(operation="angle_between_vectors", to_unit="radian", to_value=angle),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def project_onto(self, target: EngineeringVector) -> EngineeringVector:
        """Orthogonally project `self` onto `target` in the same reference frame."""
        if self.reference_frame != target.reference_frame:
            raise QuantityKindMismatchError(
                f"Cannot project across different frames: '{self.reference_frame}' vs '{target.reference_frame}'."
            )
        t_hat = target.normalize().to_numpy()
        proj = float(np.dot(self.to_numpy(), t_hat)) * t_hat
        return EngineeringVector(
            components=(float(proj[0]), float(proj[1]), float(proj[2])),
            unit=self.unit,
            dimension=self.dimension,
            quantity_kind=self.quantity_kind,
            reference_frame=self.reference_frame,
            category=VectorCategory.FREE_VECTOR
            if self.category == VectorCategory.DIRECTION
            else self.category,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="project_vector", to_unit=self.unit),
                source_kind=SourceKind.DERIVED,
            ),
        )


_ = combine_units_div  # Keep import available for future vector-scalar quotient extensions
