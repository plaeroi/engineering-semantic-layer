"""Scoped second-order Cartesian 3x3 engineering tensor representation."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from esl.core.diagnostics import DimensionalMismatchError, QuantityKindMismatchError
from esl.core.quantity import Quantity
from esl.core.quantity_kinds import get_quantity_kind
from esl.core.units import combine_units_mul, convert_value, parse_unit
from esl.provenance.records import ProvenanceEntry, ProvenanceRecord, SourceKind
from esl.spatial.rotations import RotationMatrix, _validate_matrix3x3
from esl.version import ESL_PHASE3_SCHEMA_VERSION


class TensorSymmetry(StrEnum):
    """Declared symmetry classification of a 3x3 second-order Cartesian tensor."""

    GENERAL = "general"
    SYMMETRIC = "symmetric"
    DIAGONAL = "diagonal"


class EngineeringTensor(BaseModel):
    """Immutable 3x3 second-order Cartesian tensor (e.g., stress, strain, inertia)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    components: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ]
    unit: str
    dimension: dict[str, str]
    quantity_kind: str | None = None
    reference_frame: str
    symmetry: TensorSymmetry = TensorSymmetry.GENERAL
    provenance: ProvenanceRecord

    @field_validator("components", mode="before")
    @classmethod
    def _parse_components(
        cls, v: Any
    ) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
        return _validate_matrix3x3(v)

    @model_validator(mode="after")
    def _validate_symmetry_metadata(self) -> EngineeringTensor:
        arr = np.array(self.components, dtype=np.float64)
        max_abs = float(np.max(np.abs(arr)))
        if max_abs > 0.0:
            tol = 1e-9 * max_abs
            if self.symmetry == TensorSymmetry.SYMMETRIC:
                if float(np.max(np.abs(arr - arr.T))) > tol:
                    raise ValueError("Tensor declared as SYMMETRIC is not symmetric within tolerance.")
            elif self.symmetry == TensorSymmetry.DIAGONAL:
                off_diag = arr - np.diag(np.diag(arr))
                if float(np.max(np.abs(off_diag))) > tol:
                    raise ValueError("Tensor declared as DIAGONAL has non-zero off-diagonal entries.")
        return self

    @classmethod
    def create(
        cls,
        components: Any,
        unit: str,
        *,
        reference_frame: str,
        kind: str | None = None,
        symmetry: TensorSymmetry = TensorSymmetry.GENERAL,
        source_kind: SourceKind = SourceKind.USER_INPUT,
        source_app: str | None = None,
    ) -> EngineeringTensor:
        """Construct a validated EngineeringTensor."""
        if not reference_frame.strip():
            raise ValueError("reference_frame must be non-empty.")
        parsed = _validate_matrix3x3(components)
        u_info = parse_unit(unit)
        if kind is not None:
            spec = get_quantity_kind(kind)
            if spec.dimension != u_info.dimension:
                raise DimensionalMismatchError(
                    f"Unit '{unit}' ({u_info.dimension.format_si()}) does not match "
                    f"quantity kind '{kind}' ({spec.dimension.format_si()})."
                )
        arr = np.array(parsed, dtype=np.float64)
        prov = ProvenanceRecord(
            source_kind=source_kind,
            source_app=source_app,
            original_value=float(np.trace(arr)),
            original_unit=u_info.canonical_name,
            history=(
                ProvenanceEntry(
                    operation="create_tensor",
                    to_unit=u_info.canonical_name,
                    note=f"frame={reference_frame}, symmetry={symmetry.value}",
                ),
            ),
        )
        return cls(
            components=parsed,
            unit=u_info.canonical_name,
            dimension=u_info.dimension.to_dict(),
            quantity_kind=kind,
            reference_frame=reference_frame,
            symmetry=symmetry,
            provenance=prov,
        )

    def to_numpy(self) -> np.ndarray:
        """Return a fresh float64 (3, 3) NumPy copy."""
        return np.array(self.components, dtype=np.float64, copy=True)

    def to(self, target_unit: str) -> EngineeringTensor:
        """Convert all tensor components to `target_unit`."""
        dst_info = parse_unit(target_unit)
        rows = tuple(
            tuple(convert_value(val, self.unit, target_unit)[0] for val in row)
            for row in self.components
        )
        return EngineeringTensor(
            components=_validate_matrix3x3(rows),
            unit=dst_info.canonical_name,
            dimension=self.dimension,
            quantity_kind=self.quantity_kind,
            reference_frame=self.reference_frame,
            symmetry=self.symmetry,
            provenance=self.provenance.append(
                ProvenanceEntry(
                    operation="convert_tensor",
                    from_unit=self.unit,
                    to_unit=dst_info.canonical_name,
                )
            ),
        )

    def trace(self) -> Quantity:
        """Return the first tensor invariant I1 = tr(T) as a scalar Quantity."""
        tr = float(np.trace(self.to_numpy()))
        return Quantity(
            tr,
            self.unit,
            kind=self.quantity_kind,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="tensor_trace", to_unit=self.unit, to_value=tr),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def transpose(self) -> EngineeringTensor:
        """Return the transposed EngineeringTensor."""
        arr = self.to_numpy().T
        return EngineeringTensor(
            components=_validate_matrix3x3(arr),
            unit=self.unit,
            dimension=self.dimension,
            quantity_kind=self.quantity_kind,
            reference_frame=self.reference_frame,
            symmetry=self.symmetry,
            provenance=self.provenance.append(
                ProvenanceEntry(operation="transpose_tensor", to_unit=self.unit),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def is_symmetric(self, *, atol: float = 1e-9) -> bool:
        """Return True if T == T^T within scale-aware tolerance."""
        arr = self.to_numpy()
        max_abs = float(np.max(np.abs(arr)))
        if max_abs == 0.0:
            return True
        return float(np.max(np.abs(arr - arr.T))) <= atol * max_abs

    def rotate(
        self,
        rotation: RotationMatrix,
        *,
        target_frame: str | None = None,
    ) -> EngineeringTensor:
        """Transform tensor under proper orthogonal rotation: T' = R T R^T."""
        r = rotation.to_numpy()
        t_rot = r @ self.to_numpy() @ r.T
        if self.symmetry in (TensorSymmetry.SYMMETRIC, TensorSymmetry.DIAGONAL):
            # Preserve exact symmetry against tiny floating-point rounding
            t_rot = 0.5 * (t_rot + t_rot.T)
        out_sym = (
            TensorSymmetry.SYMMETRIC
            if self.symmetry == TensorSymmetry.DIAGONAL
            else self.symmetry
        )
        dst_frame = target_frame if target_frame is not None else self.reference_frame
        return EngineeringTensor(
            components=_validate_matrix3x3(t_rot),
            unit=self.unit,
            dimension=self.dimension,
            quantity_kind=self.quantity_kind,
            reference_frame=dst_frame,
            symmetry=out_sym,
            provenance=self.provenance.append(
                ProvenanceEntry(
                    operation="rotate_tensor",
                    to_unit=self.unit,
                    note=f"{self.reference_frame} -> {dst_frame}",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def principal_values(self) -> tuple[float, float, float]:
        """Return eigenvalues sorted descending (sigma_1 >= sigma_2 >= sigma_3) for symmetric tensors."""
        if not self.is_symmetric():
            raise QuantityKindMismatchError(
                "Principal values via real spectral decomposition require a symmetric tensor."
            )
        vals = np.linalg.eigvalsh(self.to_numpy())
        desc = sorted((float(vals[0]), float(vals[1]), float(vals[2])), reverse=True)
        return (desc[0], desc[1], desc[2])

    def invariants(self) -> tuple[Quantity, Quantity, Quantity]:
        """Return principal invariants (I1, I2, I3) as scalar Quantities."""
        arr = self.to_numpy()
        i1 = float(np.trace(arr))
        i2 = 0.5 * (i1 * i1 - float(np.trace(arr @ arr)))
        i3 = float(np.linalg.det(arr))
        if not (math.isfinite(i1) and math.isfinite(i2) and math.isfinite(i3)):
            raise ValueError("Tensor invariants overflowed to non-finite values.")
        u2 = combine_units_mul(self.unit, self.unit)
        u3 = combine_units_mul(u2.canonical_name, self.unit)
        return (
            Quantity(i1, self.unit),
            Quantity(i2, u2.canonical_name),
            Quantity(i3, u3.canonical_name),
        )
