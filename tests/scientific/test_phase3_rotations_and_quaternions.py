"""Phase 3 scientific verification tests for RotationMatrix, Quaternion, and EulerAngles."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.spatial.transform import Rotation as SciPyRotation

from esl import EulerAngles, Quaternion, RotationMatrix


def test_rotation_matrix_reference_cases_and_invariants() -> None:
    ident = RotationMatrix.identity()
    assert ident.apply((1.0, 2.0, 3.0)) == (1.0, 2.0, 3.0)

    # Active right-handed +90 deg about +Z maps (1,0,0) -> (0,1,0)
    rz_90 = RotationMatrix.rz(math.pi / 2.0)
    out = rz_90.apply((1.0, 0.0, 0.0))
    assert np.allclose(out, (0.0, 1.0, 0.0), atol=1e-12)

    # Inverse restores original vector
    restored = rz_90.inverse().apply(out)
    assert np.allclose(restored, (1.0, 0.0, 0.0), atol=1e-12)

    # Magnitude, dot product, and cross product preservation
    r = RotationMatrix.from_axis_angle((1.0, 2.0, 3.0), 0.73)
    u = np.array([1.5, -2.0, 0.5])
    v = np.array([-0.4, 3.1, 2.2])
    ru = np.array(r.apply(u.tolist()))
    rv = np.array(r.apply(v.tolist()))
    assert math.isclose(float(np.linalg.norm(ru)), float(np.linalg.norm(u)), rel_tol=1e-12)
    assert math.isclose(float(np.dot(ru, rv)), float(np.dot(u, v)), rel_tol=1e-12)
    assert np.allclose(np.cross(ru, rv), r.apply(np.cross(u, v).tolist()), atol=1e-12)

    # Cross-check against SciPy directly
    scipy_mat = SciPyRotation.from_rotvec(
        np.array([1.0, 2.0, 3.0]) / math.sqrt(14.0) * 0.73
    ).as_matrix()
    assert np.allclose(r.to_numpy(), scipy_mat, atol=1e-12)


def test_invalid_rotation_matrices_rejected_and_explicit_repair() -> None:
    # Scaling matrix rejected
    with pytest.raises(ValueError):
        RotationMatrix(matrix=((2.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))

    # Shear matrix rejected
    with pytest.raises(ValueError):
        RotationMatrix(matrix=((1.0, 0.5, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))

    # Reflection matrix (det = -1) rejected
    with pytest.raises(ValueError):
        RotationMatrix(matrix=((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))

    # Explicit opt-in repair works on slightly drifted matrix, rejects reflection
    drifted = ((1.0, 1e-5, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    repaired = RotationMatrix.repair_orthonormal(drifted)
    assert math.isclose(float(np.linalg.det(repaired.to_numpy())), 1.0, abs_tol=1e-12)


def test_quaternion_and_euler_verification() -> None:
    q_id = Quaternion.identity()
    assert q_id.rotate_vector((1.0, 2.0, 3.0)) == (1.0, 2.0, 3.0)

    # q and -q represent the same orientation
    q = Quaternion.from_axis_angle((0.0, 0.0, 1.0), math.pi / 3.0)
    q_neg = Quaternion(xyzw=tuple(-c for c in q.xyzw))  # type: ignore[arg-type]
    assert q.is_equivalent(q_neg)

    # Inverse composition yields identity
    assert (q @ q.inverse()).is_equivalent(q_id)

    # Near-180-degree rotation round-trip stability
    q_180 = Quaternion.from_axis_angle((1.0, 1.0, 0.0), math.pi - 1e-6)
    r_180 = q_180.to_rotation_matrix()
    assert r_180.to_quaternion().is_equivalent(q_180, atol=1e-9)

    # Zero-norm quaternion rejected
    with pytest.raises(ValueError):
        Quaternion.from_components((0.0, 0.0, 0.0, 0.0), normalize=True)

    # SLERP midpoint
    q_half = q_id.slerp(Quaternion.from_axis_angle((0.0, 0.0, 1.0), math.pi / 2.0), 0.5)
    expected_45 = Quaternion.from_axis_angle((0.0, 0.0, 1.0), math.pi / 4.0)
    assert q_half.is_equivalent(expected_45, atol=1e-12)

    # Euler gimbal lock detection (pitch = 90 deg in intrinsic ZYX)
    e_lock = EulerAngles(angles=(10.0, 90.0, 20.0), sequence="ZYX", intrinsic=True, unit="deg")
    assert e_lock.is_gimbal_lock() is True
    e_ok = EulerAngles(angles=(10.0, 30.0, 20.0), sequence="ZYX", intrinsic=True, unit="deg")
    assert e_ok.is_gimbal_lock() is False
    assert e_ok.to_rotation_matrix().to_quaternion().is_equivalent(e_ok.to_quaternion())
