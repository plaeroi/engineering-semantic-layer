"""Deterministic CompatibilityEngine for comparing quantities, metadata, and datasets."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict

from esl.core.diagnostics import (
    DiagnosticCode,
    QuantityKindMismatchError,
    Severity,
    ValidationIssue,
)
from esl.core.quantity import Quantity
from esl.core.quantity_kinds import check_additive_kind_compatibility
from esl.version import ESL_SCHEMA_VERSION

if TYPE_CHECKING:
    from esl.datasets.contracts import EngineeringDataset
    from esl.spatial.graph import FrameGraph
    from esl.spatial.vectors import EngineeringVector
    from esl.uncertainty.models import UncertainQuantity


class CompatibilityStatus(StrEnum):
    """Result classification of a compatibility assessment."""

    COMPATIBLE = "compatible"
    CONVERSION_REQUIRED = "conversion_required"
    INCOMPATIBLE = "incompatible"
    INSUFFICIENT_INFORMATION = "insufficient_information"
    UNSUPPORTED = "unsupported"


class CompatibilityReport(BaseModel):
    """Structured compatibility assessment report."""

    model_config = ConfigDict(frozen=True)

    schema_version: str = ESL_SCHEMA_VERSION
    status: CompatibilityStatus
    is_compatible: bool
    conversion_required: bool = False
    issues: tuple[ValidationIssue, ...] = ()
    summary: str


def _sorted_issues(issues: list[ValidationIssue]) -> tuple[ValidationIssue, ...]:
    return tuple(sorted(issues, key=lambda i: (i.severity.value, i.code, i.path or "")))


class CompatibilityEngine:
    """Evaluates dimensional, semantic, unit, frame, and context compatibility without mutation."""

    def compare_quantities(
        self,
        left: Quantity,
        right: Quantity,
        *,
        left_frame: str | None = None,
        right_frame: str | None = None,
        reference_pressure: Quantity | None = None,
        left_condition: Mapping[str, Any] | None = None,
        right_condition: Mapping[str, Any] | None = None,
        path: str | None = None,
    ) -> CompatibilityReport:
        """Compare two Quantity instances under explicit frame, pressure, and condition contexts."""
        issues: list[ValidationIssue] = []

        # 1. Dimensional compatibility
        if left.dimension != right.dimension:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.DIMENSION_MISMATCH.value,
                    severity=Severity.ERROR,
                    message=(
                        f"Incompatible dimensions: '{left.unit}' ({left.dimension.format_si()}) "
                        f"vs '{right.unit}' ({right.dimension.format_si()})."
                    ),
                    path=path,
                    expected_condition=left.dimension.format_si(),
                    actual_condition=right.dimension.format_si(),
                    suggested_action="Provide quantities with matching SI dimensions.",
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.INCOMPATIBLE,
                is_compatible=False,
                issues=_sorted_issues(issues),
                summary="Quantities have incompatible physical dimensions.",
            )

        # 2. Reference-frame metadata
        if (left_frame is None) != (right_frame is None):
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message="Reference frame is specified for only one quantity.",
                    path=path,
                    expected_condition=f"Both frames declared (got {left_frame!r} vs {right_frame!r})",
                    actual_condition="Partially specified reference frame",
                    suggested_action="Declare explicit reference_frame on both quantities.",
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                is_compatible=False,
                issues=_sorted_issues(issues),
                summary="Reference frame metadata is incomplete.",
            )

        if left_frame is not None and right_frame is not None and left_frame != right_frame:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.REFERENCE_FRAME_MISMATCH.value,
                    severity=Severity.ERROR,
                    message=(
                        f"Reference frame mismatch: '{left_frame}' vs '{right_frame}'. "
                        "Coordinate frame transformation is deferred to Phase 3."
                    ),
                    path=path,
                    expected_condition=left_frame,
                    actual_condition=right_frame,
                    suggested_action="Express both quantities in the same reference frame.",
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.UNSUPPORTED,
                is_compatible=False,
                issues=_sorted_issues(issues),
                summary="Different reference frames require Phase 3 coordinate transformations.",
            )

        # 3. Quantity-kind compatibility (including gauge vs. absolute pressure)
        lk, rk = left.quantity_kind, right.quantity_kind
        pressure_pair = {lk, rk} == {"absolute_pressure", "gauge_pressure"}
        if pressure_pair:
            if reference_pressure is None:
                issues.append(
                    ValidationIssue(
                        code=DiagnosticCode.REFERENCE_PRESSURE_REQUIRED.value,
                        severity=Severity.ERROR,
                        message=(
                            "Comparing 'absolute_pressure' and 'gauge_pressure' requires an "
                            "explicit ambient reference_pressure."
                        ),
                        path=path,
                        expected_condition="Explicit reference_pressure provided",
                        actual_condition="reference_pressure=None",
                        suggested_action="Supply ambient reference_pressure (e.g., 101325 Pa).",
                    )
                )
                return CompatibilityReport(
                    status=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                    is_compatible=False,
                    issues=_sorted_issues(issues),
                    summary="Reference pressure is required to relate absolute and gauge pressure.",
                )
            # Validated reference_pressure allows explicit conversion
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.UNIT_CONVERSION_REQUIRED.value,
                    severity=Severity.INFO,
                    message="Gauge/absolute pressure offset conversion required using reference_pressure.",
                    path=path,
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.CONVERSION_REQUIRED,
                is_compatible=True,
                conversion_required=True,
                issues=_sorted_issues(issues),
                summary="Compatible with explicit reference_pressure offset conversion.",
            )

        if (lk is None) != (rk is None):
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message=(
                        f"Quantity kind is missing on one operand ({lk!r} vs {rk!r}); "
                        "cannot confirm semantic equivalence."
                    ),
                    path=path,
                    suggested_action="Assign explicit quantity_kind on both quantities.",
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                is_compatible=False,
                issues=_sorted_issues(issues),
                summary="Missing quantity_kind prevents semantic compatibility verification.",
            )

        try:
            check_additive_kind_compatibility(lk, rk)
        except QuantityKindMismatchError:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.QUANTITY_KIND_MISMATCH.value,
                    severity=Severity.ERROR,
                    message=f"Semantically incompatible quantity kinds: '{lk}' vs '{rk}'.",
                    path=path,
                    expected_condition=str(lk),
                    actual_condition=str(rk),
                    suggested_action="Ensure both quantities represent compatible physical kinds.",
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.INCOMPATIBLE,
                is_compatible=False,
                issues=_sorted_issues(issues),
                summary=f"Semantically incompatible quantity kinds: '{lk}' vs '{rk}'.",
            )

        # 4. Condition context check (e.g., measurement temperature mismatch)
        if left_condition is not None and right_condition is not None:
            for key in sorted(set(left_condition) | set(right_condition)):
                if left_condition.get(key) != right_condition.get(key):
                    issues.append(
                        ValidationIssue(
                            code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                            severity=Severity.WARNING,
                            message=(
                                f"Operating/measurement condition '{key}' differs: "
                                f"{left_condition.get(key)!r} vs {right_condition.get(key)!r}."
                            ),
                            path=path,
                            expected_condition=f"{key}={left_condition.get(key)!r}",
                            actual_condition=f"{key}={right_condition.get(key)!r}",
                            suggested_action="Align reference conditions or provide a constitutive scaling model.",
                        )
                    )
                    return CompatibilityReport(
                        status=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                        is_compatible=False,
                        issues=_sorted_issues(issues),
                        summary=f"Condition '{key}' differs between quantities.",
                    )

        # 5. Unit conversion check
        if left.unit != right.unit:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.UNIT_CONVERSION_REQUIRED.value,
                    severity=Severity.INFO,
                    message=f"Unit conversion required from '{right.unit}' to '{left.unit}'.",
                    path=path,
                    expected_condition=left.unit,
                    actual_condition=right.unit,
                    suggested_action=f"Convert using quantity.to({left.unit!r}).",
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.CONVERSION_REQUIRED,
                is_compatible=True,
                conversion_required=True,
                issues=_sorted_issues(issues),
                summary=f"Compatible after unit conversion ({right.unit} -> {left.unit}).",
            )

        return CompatibilityReport(
            status=CompatibilityStatus.COMPATIBLE,
            is_compatible=True,
            conversion_required=False,
            issues=_sorted_issues(issues),
            summary="Quantities are directly compatible.",
        )

    def compare_datasets(
        self,
        source: EngineeringDataset,
        target: EngineeringDataset,
        *,
        field_mapping: Mapping[str, str] | None = None,
    ) -> CompatibilityReport:
        """Compare two EngineeringDataset instances using an explicit field mapping."""
        if source.schema_version != target.schema_version:
            return CompatibilityReport(
                status=CompatibilityStatus.INCOMPATIBLE,
                is_compatible=False,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.UNSUPPORTED_SCHEMA_VERSION.value,
                        severity=Severity.ERROR,
                        message=(
                            f"Dataset schema versions differ: '{source.schema_version}' "
                            f"vs '{target.schema_version}'."
                        ),
                    ),
                ),
                summary="Dataset schema versions are incompatible.",
            )

        mapping = (
            dict(field_mapping)
            if field_mapping is not None
            else {name: name for name in target.fields}
        )
        all_issues: list[ValidationIssue] = []
        statuses: list[CompatibilityStatus] = []

        for target_field, source_field in sorted(mapping.items()):
            if source_field not in source.fields:
                all_issues.append(
                    ValidationIssue(
                        code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                        severity=Severity.ERROR,
                        message=f"Source dataset '{source.dataset_id}' is missing field '{source_field}'.",
                        path=f"fields.{source_field}",
                    )
                )
                statuses.append(CompatibilityStatus.INCOMPATIBLE)
                continue
            if target_field not in target.fields:
                all_issues.append(
                    ValidationIssue(
                        code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                        severity=Severity.ERROR,
                        message=f"Target dataset '{target.dataset_id}' is missing field '{target_field}'.",
                        path=f"fields.{target_field}",
                    )
                )
                statuses.append(CompatibilityStatus.INCOMPATIBLE)
                continue

            pair_report = self.compare_quantities(
                target.fields[target_field].to_quantity(),
                source.fields[source_field].to_quantity(),
                left_condition=target.conditions,
                right_condition=source.conditions,
                path=f"fields.{target_field}",
            )
            statuses.append(pair_report.status)
            all_issues.extend(pair_report.issues)

        if CompatibilityStatus.INCOMPATIBLE in statuses:
            overall = CompatibilityStatus.INCOMPATIBLE
            ok = False
        elif CompatibilityStatus.UNSUPPORTED in statuses:
            overall = CompatibilityStatus.UNSUPPORTED
            ok = False
        elif CompatibilityStatus.INSUFFICIENT_INFORMATION in statuses:
            overall = CompatibilityStatus.INSUFFICIENT_INFORMATION
            ok = False
        elif CompatibilityStatus.CONVERSION_REQUIRED in statuses:
            overall = CompatibilityStatus.CONVERSION_REQUIRED
            ok = True
        else:
            overall = CompatibilityStatus.COMPATIBLE
            ok = True

        return CompatibilityReport(
            status=overall,
            is_compatible=ok,
            conversion_required=(overall == CompatibilityStatus.CONVERSION_REQUIRED),
            issues=_sorted_issues(all_issues),
            summary=f"Dataset comparison status: {overall.value}.",
        )

    def compare_vectors(
        self,
        left: EngineeringVector,
        right: EngineeringVector,
        *,
        frame_graph: FrameGraph | None = None,
        path: str | None = None,
    ) -> CompatibilityReport:
        """Assess dimensional, semantic, unit, and reference-frame compatibility of two vectors."""
        if left.dim_vector != right.dim_vector:
            return CompatibilityReport(
                status=CompatibilityStatus.INCOMPATIBLE,
                is_compatible=False,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.DIMENSION_MISMATCH.value,
                        severity=Severity.ERROR,
                        message=(
                            f"Incompatible vector dimensions: {left.dim_vector.format_si()} "
                            f"vs {right.dim_vector.format_si()}."
                        ),
                        path=path,
                    ),
                ),
                summary="Vectors have incompatible physical dimensions.",
            )

        try:
            check_additive_kind_compatibility(left.quantity_kind, right.quantity_kind)
        except QuantityKindMismatchError:
            return CompatibilityReport(
                status=CompatibilityStatus.INCOMPATIBLE,
                is_compatible=False,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.QUANTITY_KIND_MISMATCH.value,
                        severity=Severity.ERROR,
                        message=(
                            f"Incompatible vector quantity kinds: '{left.quantity_kind}' "
                            f"vs '{right.quantity_kind}'."
                        ),
                        path=path,
                    ),
                ),
                summary="Vectors have semantically incompatible quantity kinds.",
            )

        if left.reference_frame != right.reference_frame:
            if frame_graph is None:
                return CompatibilityReport(
                    status=CompatibilityStatus.UNSUPPORTED,
                    is_compatible=False,
                    issues=(
                        ValidationIssue(
                            code=DiagnosticCode.REFERENCE_FRAME_MISMATCH.value,
                            severity=Severity.ERROR,
                            message=(
                                f"Vector reference frames differ ('{left.reference_frame}' vs "
                                f"'{right.reference_frame}') and no FrameGraph was provided."
                            ),
                            path=path,
                        ),
                    ),
                    summary="Reference frame transformation required (supply FrameGraph).",
                )
            try:
                src_f = frame_graph.get_frame(right.reference_frame)
                dst_f = frame_graph.get_frame(left.reference_frame)
                if src_f.handedness != dst_f.handedness:
                    return CompatibilityReport(
                        status=CompatibilityStatus.UNSUPPORTED,
                        is_compatible=False,
                        issues=(
                            ValidationIssue(
                                code=DiagnosticCode.REFERENCE_FRAME_MISMATCH.value,
                                severity=Severity.ERROR,
                                message="Handedness-changing frame conversion is unsupported.",
                                path=path,
                            ),
                        ),
                        summary="Handedness-changing transformation is unsupported.",
                    )
                if not frame_graph.has_path(right.reference_frame, left.reference_frame):
                    return CompatibilityReport(
                        status=CompatibilityStatus.INCOMPATIBLE,
                        is_compatible=False,
                        issues=(
                            ValidationIssue(
                                code=DiagnosticCode.REFERENCE_FRAME_MISMATCH.value,
                                severity=Severity.ERROR,
                                message=(
                                    f"Frames '{right.reference_frame}' and '{left.reference_frame}' "
                                    "are disconnected in FrameGraph."
                                ),
                                path=path,
                            ),
                        ),
                        summary="Frames are disconnected in FrameGraph.",
                    )
            except KeyError as exc:
                return CompatibilityReport(
                    status=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                    is_compatible=False,
                    issues=(
                        ValidationIssue(
                            code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                            severity=Severity.WARNING,
                            message=f"Unregistered reference frame: {exc}",
                            path=path,
                        ),
                    ),
                    summary="Reference frame is not registered in FrameGraph.",
                )

            return CompatibilityReport(
                status=CompatibilityStatus.CONVERSION_REQUIRED,
                is_compatible=True,
                conversion_required=True,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.UNIT_CONVERSION_REQUIRED.value,
                        severity=Severity.INFO,
                        message=(
                            f"Frame transformation available from '{right.reference_frame}' "
                            f"to '{left.reference_frame}'."
                        ),
                        path=path,
                    ),
                ),
                summary="Vectors are compatible via FrameGraph transformation.",
            )

        if left.unit != right.unit:
            return CompatibilityReport(
                status=CompatibilityStatus.CONVERSION_REQUIRED,
                is_compatible=True,
                conversion_required=True,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.UNIT_CONVERSION_REQUIRED.value,
                        severity=Severity.INFO,
                        message=f"Unit conversion required from '{right.unit}' to '{left.unit}'.",
                        path=path,
                    ),
                ),
                summary="Vectors are compatible after unit conversion.",
            )

        return CompatibilityReport(
            status=CompatibilityStatus.COMPATIBLE,
            is_compatible=True,
            conversion_required=False,
            summary="Vectors are directly compatible.",
        )

    def compare_uncertain_quantities(
        self,
        left: UncertainQuantity,
        right: UncertainQuantity,
        *,
        path: str | None = None,
    ) -> CompatibilityReport:
        """Assess compatibility of two UncertainQuantity instances without mutating inputs."""
        base_report = self.compare_quantities(
            left.nominal_quantity(),
            right.nominal_quantity(),
            path=path,
        )
        if not base_report.is_compatible:
            return base_report
        issues = list(base_report.issues)
        if (left.distribution is None) != (right.distribution is None):
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message="DistributionSpecification is declared on only one UncertainQuantity.",
                    path=path,
                )
            )
            return CompatibilityReport(
                status=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                is_compatible=False,
                issues=_sorted_issues(issues),
                summary="Distribution metadata is incomplete across compared quantities.",
            )
        return base_report
