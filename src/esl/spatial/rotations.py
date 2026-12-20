"""Validated 3D rotation representations: RotationMatrix, Quaternion, and EulerAngles.

Conventions:
- Column vectors: v' = R @ v (active rotation in a single frame).
- Right-handed positive rotation about +Z by +90 deg maps (1, 0, 0) to (0, 1, 0).
- Quaternions use scalar-last ordering [x, y, z, w] matching SciPy `scalar_first=False`.
- Euler angles require an explicit 3-axis sequence, intrinsic/extrinsic flag, and angular unit.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from scipy.spatial.transform import Rotation as SciPyRotation  # type: ignore[import-untyped]

from esl.version import ESL_PHASE3_SCHEMA_VERSION

_DEFAULT_ATOL: float = 1e-9
_VALID_EULER_SEQUENCES: frozenset[str] = frozenset(
    {
        "XYZ",
        "XZY",
        "YXZ",
        "YZX",
        "ZXY",
        "ZYX",
        "XYX",
        "XZX",
        "YXY",
        "YZY",
        "ZXZ",
        "ZYZ",
    }
)


def _check_finite_float(val: Any) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise TypeError(f"Expected int or float, got {type(val).__name__}.")
    fval = float(val)
    if not math.isfinite(fval):
        raise ValueError(f"Expected finite number, got {val!r}.")
    return fval


def _validate_matrix3x3(
    raw: Any,
) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    if isinstance(raw, np.ndarray):
        raw = raw.tolist()
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise ValueError("Rotation matrix must be a 3x3 sequence.")
    rows: list[tuple[float, float, float]] = []
    for row in raw:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            raise ValueError("Each row of a 3x3 rotation matrix must have length 3.")
        rows.append(
            (
                _check_finite_float(row[0]),
                _check_finite_float(row[1]),
                _check_finite_float(row[2]),
            )
        )
    return (rows[0], rows[1], rows[2])


class RotationMatrix(BaseModel):
    """Immutable, validated SO(3) proper rotation matrix (R^T R = I, det(R) = +1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    matrix: tuple[
        tuple[float, float, float],
        tuple[float, float, float],
        tuple[float, float, float],
    ]

    @field_validator("matrix", mode="before")
    @classmethod
    def _parse_matrix(
        cls, v: Any
    ) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
        return _validate_matrix3x3(v)

    @model_validator(mode="after")
    def _validate_so3(self) -> RotationMatrix:
        arr = np.array(self.matrix, dtype=np.float64)
        det = float(np.linalg.det(arr))
        if math.isclose(det, -1.0, abs_tol=_DEFAULT_ATOL):
            raise ValueError(
                f"Reflection matrix (det={det:.6g}) cannot be represented as a proper RotationMatrix."
            )
        if not math.isclose(det, 1.0, abs_tol=_DEFAULT_ATOL):
            raise ValueError(
                f"Invalid rotation determinant det={det:.6g}; expected +1 within tol={_DEFAULT_ATOL}."
            )
        ortho_err = float(np.max(np.abs(arr.T @ arr - np.eye(3))))
        if ortho_err > _DEFAULT_ATOL:
            raise ValueError(
                f"Matrix is not orthogonal (max |R^T R - I| = {ortho_err:.3e} > {_DEFAULT_ATOL})."
            )
        return self

    def to_numpy(self) -> np.ndarray:
        """Return a fresh float64 (3, 3) NumPy copy."""
        return np.array(self.matrix, dtype=np.float64, copy=True)

    @classmethod
    def identity(cls) -> RotationMatrix:
        return cls(matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))

    @classmethod
    def from_axis_angle(cls, axis: Sequence[int | float], angle_rad: float) -> RotationMatrix:
        ang = _check_finite_float(angle_rad)
        if len(axis) != 3:
            raise ValueError("Axis must have 3 components.")
        ax = np.array([_check_finite_float(c) for c in axis], dtype=np.float64)
        norm = float(np.linalg.norm(ax))
        if norm == 0.0:
            raise ValueError("Rotation axis cannot be zero-length.")
        rotvec = (ax / norm) * ang
        mat = SciPyRotation.from_rotvec(rotvec).as_matrix()
        return cls(matrix=mat)

    @classmethod
    def rx(cls, angle_rad: float) -> RotationMatrix:
        return cls.from_axis_angle((1.0, 0.0, 0.0), angle_rad)

    @classmethod
    def ry(cls, angle_rad: float) -> RotationMatrix:
        return cls.from_axis_angle((0.0, 1.0, 0.0), angle_rad)

    @classmethod
    def rz(cls, angle_rad: float) -> RotationMatrix:
        return cls.from_axis_angle((0.0, 0.0, 1.0), angle_rad)

    @classmethod
    def repair_orthonormal(cls, raw_matrix: Any) -> RotationMatrix:
        """Explicit opt-in SVD projection onto SO(3) for slightly drifted numerical matrices."""
        parsed = _validate_matrix3x3(raw_matrix)
        arr = np.array(parsed, dtype=np.float64)
        u, _, vt = np.linalg.svd(arr)
        proj = u @ vt
        if float(np.linalg.det(proj)) < 0.0:
            raise ValueError("Cannot repair a reflection/improper matrix into a proper RotationMatrix.")
        return cls(matrix=_validate_matrix3x3(proj))

    def compose(self, other: RotationMatrix) -> RotationMatrix:
        """Return matrix product self @ other."""
        return RotationMatrix(matrix=_validate_matrix3x3(self.to_numpy() @ other.to_numpy()))

    def __matmul__(self, other: object) -> Any:
        if isinstance(other, RotationMatrix):
            return self.compose(other)
        return NotImplemented

    def inverse(self) -> RotationMatrix:
        """Return R^T (exact inverse for orthogonal SO(3) matrices)."""
        return RotationMatrix(matrix=_validate_matrix3x3(self.to_numpy().T))

    def apply(self, vec: Sequence[int | float]) -> tuple[float, float, float]:
        """Rotate a 3-component column vector: v' = R @ v."""
        if len(vec) != 3:
            raise ValueError("Vector must have 3 components.")
        arr = np.array([_check_finite_float(c) for c in vec], dtype=np.float64)
        out = self.to_numpy() @ arr
        return (float(out[0]), float(out[1]), float(out[2]))

    def to_quaternion(self) -> Quaternion:
        """Convert to a unit Quaternion in [x, y, z, w] order."""
        q = SciPyRotation.from_matrix(self.to_numpy()).as_quat(scalar_first=False)
        return Quaternion(xyzw=(float(q[0]), float(q[1]), float(q[2]), float(q[3])))

    def to_euler(
        self,
        sequence: str,
        *,
        intrinsic: bool = True,
        unit: Literal["rad", "deg"] = "rad",
    ) -> EulerAngles:
        """Convert to EulerAngles under an explicit sequence and intrinsic/extrinsic convention."""
        seq = sequence.upper()
        if seq not in _VALID_EULER_SEQUENCES:
            raise ValueError(f"Unsupported Euler sequence '{sequence}'.")
        scipy_seq = seq if intrinsic else seq.lower()
        degrees = unit == "deg"
        ang = SciPyRotation.from_matrix(self.to_numpy()).as_euler(scipy_seq, degrees=degrees)
        return EulerAngles(
            angles=(float(ang[0]), float(ang[1]), float(ang[2])),
            sequence=seq,
            intrinsic=intrinsic,
            unit=unit,
        )


class Quaternion(BaseModel):
    """Immutable unit quaternion in scalar-last [x, y, z, w] convention."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    convention: Literal["xyzw"] = "xyzw"
    xyzw: tuple[float, float, float, float]

    @field_validator("xyzw", mode="before")
    @classmethod
    def _parse_xyzw(cls, v: Any) -> tuple[float, float, float, float]:
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)) or len(v) != 4:
            raise ValueError("Quaternion xyzw must be a 4-element sequence.")
        return (
            _check_finite_float(v[0]),
            _check_finite_float(v[1]),
            _check_finite_float(v[2]),
            _check_finite_float(v[3]),
        )

    @model_validator(mode="after")
    def _validate_unit_norm(self) -> Quaternion:
        norm = math.sqrt(sum(c * c for c in self.xyzw))
        if norm < 1e-12:
            raise ValueError("Zero-norm quaternion is invalid.")
        if abs(norm - 1.0) > _DEFAULT_ATOL:
            raise ValueError(
                f"Quaternion must be unit-norm (norm={norm:.12g}, tol={_DEFAULT_ATOL}). "
                "Use Quaternion.from_components(..., normalize=True) for explicit normalization."
            )
        return self

    @classmethod
    def identity(cls) -> Quaternion:
        return cls(xyzw=(0.0, 0.0, 0.0, 1.0))

    @classmethod
    def from_components(
        cls,
        xyzw: Sequence[int | float],
        *,
        normalize: bool = False,
    ) -> Quaternion:
        """Construct a Quaternion, optionally performing explicit unit normalization."""
        if len(xyzw) != 4:
            raise ValueError("Quaternion must have 4 components.")
        vals = [_check_finite_float(c) for c in xyzw]
        norm = math.sqrt(sum(c * c for c in vals))
        if norm < 1e-12:
            raise ValueError("Cannot construct or normalize a zero-norm quaternion.")
        if normalize:
            vals = [c / norm for c in vals]
        return cls(xyzw=(vals[0], vals[1], vals[2], vals[3]))

    @classmethod
    def from_axis_angle(cls, axis: Sequence[int | float], angle_rad: float) -> Quaternion:
        return RotationMatrix.from_axis_angle(axis, angle_rad).to_quaternion()

    @classmethod
    def from_rotation_matrix(cls, rot: RotationMatrix) -> Quaternion:
        return rot.to_quaternion()

    def to_numpy(self) -> np.ndarray:
        """Return a fresh float64 (4,) [x, y, z, w] NumPy copy."""
        return np.array(self.xyzw, dtype=np.float64, copy=True)

    def to_rotation_matrix(self) -> RotationMatrix:
        mat = SciPyRotation.from_quat(self.to_numpy(), scalar_first=False).as_matrix()
        return RotationMatrix(matrix=mat)

    def to_euler(
        self,
        sequence: str,
        *,
        intrinsic: bool = True,
        unit: Literal["rad", "deg"] = "rad",
    ) -> EulerAngles:
        return self.to_rotation_matrix().to_euler(sequence, intrinsic=intrinsic, unit=unit)

    def compose(self, other: Quaternion) -> Quaternion:
        r = SciPyRotation.from_quat(self.to_numpy(), scalar_first=False) * SciPyRotation.from_quat(
            other.to_numpy(), scalar_first=False
        )
        q = r.as_quat(scalar_first=False)
        return Quaternion(xyzw=(float(q[0]), float(q[1]), float(q[2]), float(q[3])))

    def __matmul__(self, other: object) -> Any:
        if isinstance(other, Quaternion):
            return self.compose(other)
        return NotImplemented

    def inverse(self) -> Quaternion:
        """Return unit quaternion conjugate [-x, -y, -z, w]."""
        x, y, z, w = self.xyzw
        return Quaternion(xyzw=(-x, -y, -z, w))

    def rotate_vector(self, vec: Sequence[int | float]) -> tuple[float, float, float]:
        """Rotate a 3D vector using this quaternion."""
        return self.to_rotation_matrix().apply(vec)

    def is_equivalent(self, other: Quaternion, *, atol: float = _DEFAULT_ATOL) -> bool:
        """Return True if `self` and `other` represent the same 3D orientation (q ~ -q)."""
        dot = abs(float(np.dot(self.to_numpy(), other.to_numpy())))
        return abs(1.0 - dot) <= atol

    def slerp(self, other: Quaternion, t: float) -> Quaternion:
        """Shortest-arc spherical linear interpolation for t in [0, 1]."""
        t_val = _check_finite_float(t)
        if not (0.0 <= t_val <= 1.0):
            raise ValueError(f"SLERP parameter t must be in [0, 1], got {t_val}.")
        q1 = self.to_numpy()
        q2 = other.to_numpy()
        dot = float(np.dot(q1, q2))
        if dot < 0.0:
            q2 = -q2
            dot = -dot
        dot = min(max(dot, -1.0), 1.0)
        if dot > 1.0 - 1e-12:
            res = q1 + t_val * (q2 - q1)
            res = res / float(np.linalg.norm(res))
        else:
            theta_0 = math.acos(dot)
            sin_theta_0 = math.sin(theta_0)
            theta = theta_0 * t_val
            s1 = math.sin(theta_0 - theta) / sin_theta_0
            s2 = math.sin(theta) / sin_theta_0
            res = s1 * q1 + s2 * q2
        return Quaternion.from_components(res.tolist(), normalize=True)


class EulerAngles(BaseModel):
    """Immutable Euler-angle representation with explicit sequence, convention, and unit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.3.0"] = ESL_PHASE3_SCHEMA_VERSION
    angles: tuple[float, float, float]
    sequence: str
    intrinsic: bool
    unit: Literal["rad", "deg"] = "rad"

    @field_validator("angles", mode="before")
    @classmethod
    def _parse_angles(cls, v: Any) -> tuple[float, float, float]:
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)) or len(v) != 3:
            raise ValueError("Euler angles must be a 3-element sequence.")
        return (
            _check_finite_float(v[0]),
            _check_finite_float(v[1]),
            _check_finite_float(v[2]),
        )

    @field_validator("sequence")
    @classmethod
    def _validate_sequence(cls, v: str) -> str:
        seq = v.upper().strip()
        if seq not in _VALID_EULER_SEQUENCES:
            raise ValueError(
                f"Invalid Euler sequence '{v}'. Must be one of {sorted(_VALID_EULER_SEQUENCES)}."
            )
        return seq

    def is_gimbal_lock(self, *, atol: float = 1e-6) -> bool:
        """Detect singular gimbal-lock configuration on the middle Euler angle."""
        theta2 = self.angles[1] if self.unit == "rad" else math.radians(self.angles[1])
        is_proper_euler = self.sequence[0] == self.sequence[2]
        if is_proper_euler:
            return abs(math.sin(theta2)) <= atol
        return abs(math.cos(theta2)) <= atol

    def to_rotation_matrix(self) -> RotationMatrix:
        scipy_seq = self.sequence if self.intrinsic else self.sequence.lower()
        mat = SciPyRotation.from_euler(
            scipy_seq,
            list(self.angles),
            degrees=(self.unit == "deg"),
        ).as_matrix()
        return RotationMatrix(matrix=mat)

    def to_quaternion(self) -> Quaternion:
        return self.to_rotation_matrix().to_quaternion()
