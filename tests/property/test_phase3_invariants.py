"""Hypothesis property-based invariants for Phase 3 spatial engineering."""

from __future__ import annotations

import math

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from esl import EngineeringVector, Quaternion, RigidTransformation, RotationMatrix, VectorCategory

_UNIT_COORD = st.floats(min_value=-1e3, max_value=1e3, allow_nan=False, allow_infinity=False)


@given(
    ax=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    ay=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    az=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    angle=st.floats(min_value=-2 * math.pi, max_value=2 * math.pi, allow_nan=False, allow_infinity=False),
    vx=_UNIT_COORD,
    vy=_UNIT_COORD,
    vz=_UNIT_COORD,
)
def test_rotation_preserves_vector_norm_and_quaternion_equivalence(
    ax: float, ay: float, az: float, angle: float, vx: float, vy: float, vz: float
) -> None:
    if ax * ax + ay * ay + az * az < 1e-8:
        return
    r = RotationMatrix.from_axis_angle((ax, ay, az), angle)
    v = np.array([vx, vy, vz], dtype=np.float64)
    rv = np.array(r.apply(v.tolist()), dtype=np.float64)
    assert math.isclose(float(np.linalg.norm(rv)), float(np.linalg.norm(v)), rel_tol=1e-11, abs_tol=1e-12)

    q = r.to_quaternion()
    q_neg = Quaternion(xyzw=(-q.xyzw[0], -q.xyzw[1], -q.xyzw[2], -q.xyzw[3]))
    assert q.is_equivalent(q_neg, atol=1e-11)
    assert (q @ q.inverse()).is_equivalent(Quaternion.identity(), atol=1e-11)


@given(
    px=_UNIT_COORD,
    py=_UNIT_COORD,
    pz=_UNIT_COORD,
    tx=_UNIT_COORD,
    ty=_UNIT_COORD,
    tz=_UNIT_COORD,
    angle=st.floats(min_value=-math.pi, max_value=math.pi, allow_nan=False, allow_infinity=False),
)
def test_rigid_transform_inverse_roundtrip_invariant(
    px: float, py: float, pz: float, tx: float, ty: float, tz: float, angle: float
) -> None:
    tf = RigidTransformation.create(
        "src",
        "dst",
        rotation=RotationMatrix.rz(angle),
        translation=(tx, ty, tz),
        translation_unit="m",
    )
    pt = EngineeringVector.create(
        (px, py, pz),
        "m",
        reference_frame="src",
        kind="length",
        category=VectorCategory.SPATIAL_POINT,
    )
    restored = tf.inverse().transform_point(tf.transform_point(pt))
    assert np.allclose(restored.to_numpy(), pt.to_numpy(), rtol=1e-10, atol=1e-10)
