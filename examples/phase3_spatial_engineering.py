"""Phase 3 quick-start example: ReferenceFrames, Vectors, Rotations, FrameGraph, and Tensors."""

from __future__ import annotations

import math

from esl import (
    CompatibilityEngine,
    EngineeringTensor,
    EngineeringVector,
    FrameCategory,
    FrameGraph,
    Quaternion,
    ReferenceFrame,
    RigidTransformation,
    RotationMatrix,
    TensorSymmetry,
    VectorCategory,
)


def main() -> None:
    # 1. Reference frames & FrameGraph
    f_global = ReferenceFrame(frame_id="global", name="GlobalNED", category=FrameCategory.GLOBAL)
    f_body = ReferenceFrame(frame_id="body", name="AircraftBody", category=FrameCategory.BODY_FIXED)
    f_wing = ReferenceFrame(frame_id="wing", name="WingLocal", category=FrameCategory.GEOMETRY_LOCAL)

    graph = FrameGraph()
    for frame in (f_global, f_body, f_wing):
        graph.register_frame(frame)

    t_body_global = RigidTransformation.create(
        "body",
        "global",
        rotation=RotationMatrix.rz(math.pi / 2.0),
        translation=(100.0, 0.0, 0.0),
        translation_unit="m",
    )
    t_wing_body = RigidTransformation.create(
        "wing",
        "body",
        translation=(0.0, 2000.0, 0.0),
        translation_unit="mm",
    )
    graph.register_transformation(t_body_global)
    graph.register_transformation(t_wing_body)

    # 2. Local geometry point transformation via multi-step FrameGraph resolution
    pt_wing = EngineeringVector.create(
        (0.5, 0.0, 0.0),
        "m",
        reference_frame="wing",
        kind="length",
        category=VectorCategory.SPATIAL_POINT,
    )
    resolved = graph.resolve_transformation("wing", "global")
    pt_global = resolved.transform_point(pt_wing)
    print(f"Wing point in global (m): {pt_global.components}")

    # 3. Unit-aware force vector (translation-invariant)
    lift_body = EngineeringVector.create(
        (0.0, 0.0, 12.5),
        "kN",
        reference_frame="body",
        kind="lift_force",
        category=VectorCategory.FREE_VECTOR,
    )
    lift_global = t_body_global.transform_vector(lift_body).to("N")
    print(f"Lift in global (N): {lift_global.components}")

    # 4. Quaternion orientation & Spatial CompatibilityEngine
    q_pitch = Quaternion.from_axis_angle((0.0, 1.0, 0.0), math.radians(5.0))
    print(f"Pitch quaternion (xyzw): {q_pitch.xyzw}")

    compat = CompatibilityEngine().compare_vectors(pt_global, pt_wing, frame_graph=graph)
    print(f"Spatial compatibility: {compat.status.value}")

    # 5. Second-order stress tensor transformation
    stress = EngineeringTensor.create(
        ((120.0, 15.0, 0.0), (15.0, 40.0, 0.0), (0.0, 0.0, 10.0)),
        "MPa",
        reference_frame="body",
        kind="normal_stress",
        symmetry=TensorSymmetry.SYMMETRIC,
    )
    stress_global = stress.rotate(t_body_global.rotation, target_frame="global")
    print(f"Principal stresses (MPa): {stress_global.principal_values()}")


if __name__ == "__main__":
    main()
