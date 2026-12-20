"""Bounded, deterministic reference-frame graph and transformation resolver.

Note:
    Supports static rigid transformations between frames of identical handedness.
    Time-dependent transformations and handedness-changing reflections are deferred.
"""

from __future__ import annotations

from collections import deque

import numpy as np

from esl.core.diagnostics import QuantityKindMismatchError
from esl.core.units import convert_value
from esl.spatial.frames import ReferenceFrame
from esl.spatial.transforms import RigidTransformation


def _transforms_agree(
    a: RigidTransformation,
    b: RigidTransformation,
    *,
    rot_atol: float = 1e-7,
    trans_atol: float = 1e-7,
) -> bool:
    rot_err = float(np.max(np.abs(a.rotation.to_numpy() - b.rotation.to_numpy())))
    if rot_err > rot_atol:
        return False
    t_b = np.array(
        [convert_value(c, b.translation_unit, a.translation_unit)[0] for c in b.translation],
        dtype=np.float64,
    )
    t_a = np.array(a.translation, dtype=np.float64)
    return float(np.max(np.abs(t_a - t_b))) <= trans_atol


class FrameGraph:
    """Deterministic registry of ReferenceFrames and static RigidTransformations."""

    def __init__(self, *, max_depth: int = 16) -> None:
        self._frames: dict[str, ReferenceFrame] = {}
        self._edges: dict[str, dict[str, RigidTransformation]] = {}
        self._max_depth = max_depth

    def register_frame(self, frame: ReferenceFrame) -> None:
        """Register a ReferenceFrame; reject duplicate conflicting definitions."""
        existing = self._frames.get(frame.frame_id)
        if existing is not None:
            if existing != frame:
                raise ValueError(
                    f"ReferenceFrame '{frame.frame_id}' is already registered with a different definition."
                )
            return
        self._frames[frame.frame_id] = frame
        self._edges.setdefault(frame.frame_id, {})

    def get_frame(self, frame_id: str) -> ReferenceFrame:
        """Return the registered ReferenceFrame for `frame_id`."""
        frame = self._frames.get(frame_id)
        if frame is None:
            raise KeyError(f"ReferenceFrame '{frame_id}' is not registered.")
        return frame

    def register_transformation(self, transform: RigidTransformation) -> None:
        """Register a RigidTransformation and its inverse, enforcing handedness and consistency."""
        src = self.get_frame(transform.source_frame)
        dst = self.get_frame(transform.target_frame)

        if src.handedness != dst.handedness:
            raise QuantityKindMismatchError(
                f"Handedness-changing transformation from '{src.frame_id}' ({src.handedness.value}) "
                f"to '{dst.frame_id}' ({dst.handedness.value}) is unsupported in v0.3.0."
            )

        existing_direct = self._edges[src.frame_id].get(dst.frame_id)
        if existing_direct is not None:
            if not _transforms_agree(existing_direct, transform):
                raise ValueError(
                    f"Conflicting transformation already registered for '{src.frame_id}' -> '{dst.frame_id}'."
                )
            return

        if self.has_path(src.frame_id, dst.frame_id):
            resolved = self.resolve_transformation(src.frame_id, dst.frame_id)
            if not _transforms_agree(resolved, transform):
                raise ValueError(
                    f"Conflicting cycle detected for '{src.frame_id}' -> '{dst.frame_id}'."
                )

        self._edges[src.frame_id][dst.frame_id] = transform
        self._edges[dst.frame_id][src.frame_id] = transform.inverse()

    def has_path(self, source_frame: str, target_frame: str) -> bool:
        """Return True if both frames are registered and connected within `max_depth`."""
        if source_frame not in self._frames or target_frame not in self._frames:
            return False
        if source_frame == target_frame:
            return True
        visited: set[str] = {source_frame}
        queue: deque[tuple[str, int]] = deque([(source_frame, 0)])
        while queue:
            current, depth = queue.popleft()
            if depth >= self._max_depth:
                continue
            for neighbor in sorted(self._edges.get(current, {})):
                if neighbor == target_frame:
                    return True
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, depth + 1))
        return False

    def resolve_transformation(
        self,
        source_frame: str,
        target_frame: str,
    ) -> RigidTransformation:
        """Resolve direct, inverse, or multi-step RigidTransformation from `source_frame` to `target_frame`."""
        src = self.get_frame(source_frame)
        dst = self.get_frame(target_frame)
        if src.handedness != dst.handedness:
            raise QuantityKindMismatchError(
                f"Handedness-changing transformation from '{source_frame}' to '{target_frame}' is unsupported."
            )
        if source_frame == target_frame:
            return RigidTransformation.identity(source_frame, translation_unit=src.length_unit)

        if target_frame in self._edges[source_frame]:
            return self._edges[source_frame][target_frame]

        visited: set[str] = {source_frame}
        queue: deque[tuple[str, list[RigidTransformation]]] = deque([(source_frame, [])])
        while queue:
            current, path = queue.popleft()
            if len(path) >= self._max_depth:
                continue
            for neighbor in sorted(self._edges.get(current, {})):
                edge = self._edges[current][neighbor]
                next_path = [*path, edge]
                if neighbor == target_frame:
                    composed = next_path[0]
                    for step in next_path[1:]:
                        composed = step.compose(composed)
                    return composed
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, next_path))

        raise ValueError(
            f"No transformation path exists between disconnected frames '{source_frame}' and '{target_frame}'."
        )
