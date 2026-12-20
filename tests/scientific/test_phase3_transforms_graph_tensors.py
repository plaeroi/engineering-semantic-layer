"""Phase 3 tests for vectors, rigid transforms, frame graph, compatibility, and tensors."""

from __future__ import annotations

import math

import numpy as np
import pytest

from esl import (
    CompatibilityEngine,
    CompatibilityStatus,
    DimensionalMismatchError,
    EngineeringTensor,
    EngineeringVector,
    FrameCategory,
    FrameGraph,
    Handedness,
    QuantityKindMismatchError,
    ReferenceFrame,
    RigidTransformation,
    RotationMatrix,
    TensorSymmetry,
    VectorCategory,
)


def test_engineering_vector_operations_and_guards() -> None:
    v1 = EngineeringVector.create((3.0, 4.0, 0.0), "m", reference_frame="global", kind="length")
    assert math.isclose(v1.magnitude().value, 5.0, rel_tol=1e-12)

    ux = EngineeringVector.create((1.0, 0.0, 0.0), "m", reference_frame="global", kind="length")
    uy = EngineeringVector.create((0.0, 1.0, 0.0), "m", reference_frame="global", kind="length")
    assert math.isclose(ux.dot(uy).value, 0.0, abs_tol=1e-12)
    uz = ux.cross(uy)
    assert uz.category == VectorCategory.AXIAL
    assert np.allclose(uz.to_numpy(), (0.0, 0.0, 1.0), atol=1e-12)

    # Defensive copy immutability: mutating returned numpy array does not mutate vector
    arr = ux.to_numpy()
    arr[0] = 999.0
    assert ux.components == (1.0, 0.0, 0.0)

    # Zero-vector normalization rejected
    zero_v = EngineeringVector.create((0.0, 0.0, 0.0), "m", reference_frame="global")
    with pytest.raises(ValueError):
        zero_v.normalize()

    # Frame mismatch rejected
    other_frame = EngineeringVector.create((1.0, 0.0, 0.0), "m", reference_frame="body")
    with pytest.raises(QuantityKindMismatchError):
        _ = ux + other_frame


def test_rigid_transformation_point_vs_free_vector_and_frame_graph() -> None:
    f_global = ReferenceFrame(frame_id="global", name="Global", category=FrameCategory.GLOBAL)
    f_body = ReferenceFrame(frame_id="body", name="Body", category=FrameCategory.BODY_FIXED)
    f_sensor = ReferenceFrame(frame_id="sensor", name="Sensor", category=FrameCategory.LOCAL)
    f_left = ReferenceFrame(
        frame_id="left",
        name="LeftHanded",
        category=FrameCategory.LOCAL,
        handedness=Handedness.LEFT_HANDED,
    )

    t_body_to_global = RigidTransformation.create(
        "body",
        "global",
        rotation=RotationMatrix.rz(math.pi / 2.0),
        translation=(10.0, 0.0, 0.0),
        translation_unit="m",
    )
    t_sensor_to_body = RigidTransformation.create(
        "sensor",
        "body",
        translation=(1000.0, 0.0, 0.0),
        translation_unit="mm",
    )

    # Point undergoes rotation + translation
    pt_body = EngineeringVector.create(
        (1.0, 0.0, 0.0), "m", reference_frame="body", kind="length", category=VectorCategory.SPATIAL_POINT
    )
    pt_global = t_body_to_global.transform_point(pt_body)
    assert pt_global.reference_frame == "global"
    assert np.allclose(pt_global.to_numpy(), (10.0, 1.0, 0.0), atol=1e-12)

    # Round-trip inverse restores original point
    pt_restored = t_body_to_global.inverse().transform_point(pt_global)
    assert np.allclose(pt_restored.to_numpy(), (1.0, 0.0, 0.0), atol=1e-12)

    # Free vector undergoes rotation only (translation-invariant)
    f_vec = EngineeringVector.create(
        (1.0, 0.0, 0.0), "N", reference_frame="body", kind="force", category=VectorCategory.FREE_VECTOR
    )
    f_global_vec = t_body_to_global.transform_vector(f_vec)
    assert np.allclose(f_global_vec.to_numpy(), (0.0, 1.0, 0.0), atol=1e-12)

    # FrameGraph multi-step resolution
    graph = FrameGraph()
    for f in (f_global, f_body, f_sensor, f_left):
        graph.register_frame(f)
    graph.register_transformation(t_body_to_global)
    graph.register_transformation(t_sensor_to_body)

    resolved = graph.resolve_transformation("sensor", "global")
    pt_sensor = EngineeringVector.create(
        (0.0, 0.0, 0.0), "m", reference_frame="sensor", kind="length", category=VectorCategory.SPATIAL_POINT
    )
    pt_in_global = resolved.transform_point(pt_sensor)
    # sensor origin (0,0,0) -> body (1,0,0) m -> global (10,1,0) m
    assert np.allclose(pt_in_global.to_numpy(), (10.0, 1.0, 0.0), atol=1e-12)

    # Handedness-changing transform rejected
    with pytest.raises(QuantityKindMismatchError):
        graph.register_transformation(RigidTransformation.create("left", "global"))

    # Conflicting cycle rejected
    with pytest.raises(ValueError):
        graph.register_transformation(
            RigidTransformation.create("sensor", "global", translation=(99.0, 0.0, 0.0))
        )

    # CompatibilityEngine integration
    engine = CompatibilityEngine()
    rep = engine.compare_vectors(pt_global, pt_sensor, frame_graph=graph)
    assert rep.status == CompatibilityStatus.CONVERSION_REQUIRED
    assert rep.is_compatible is True


def test_engineering_tensor_invariants_and_serialization() -> None:
    stress = EngineeringTensor.create(
        ((100.0, 20.0, 0.0), (20.0, 50.0, 0.0), (0.0, 0.0, 10.0)),
        "MPa",
        reference_frame="body",
        kind="normal_stress",
        symmetry=TensorSymmetry.SYMMETRIC,
    )
    rot = RotationMatrix.from_axis_angle((1.0, 1.0, 1.0), 0.9)
    rotated = stress.rotate(rot, target_frame="global")

    assert rotated.is_symmetric()
    assert math.isclose(rotated.trace().value, stress.trace().value, rel_tol=1e-12)
    assert np.allclose(rotated.principal_values(), stress.principal_values(), rtol=1e-11)

    # Round-trip back via inverse rotation
    back = rotated.rotate(rot.inverse(), target_frame="body")
    assert np.allclose(back.to_numpy(), stress.to_numpy(), atol=1e-10)

    # JSON round-trip
    restored = EngineeringTensor.model_validate_json(stress.model_dump_json())
    assert restored == stress

    # Stress vs strain dimension mismatch rejected
    with pytest.raises(DimensionalMismatchError):
        EngineeringTensor.create(
            ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
            "MPa",
            reference_frame="body",
            kind="normal_strain",
        )
