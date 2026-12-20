"""Dataset intelligence: statistical summaries, missing-data detection, outliers, and comparison."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from pydantic import BaseModel, ConfigDict

from esl.compatibility.engine import CompatibilityStatus
from esl.core.quantity import Quantity
from esl.datasets.contracts import EngineeringDataset


class DatasetFieldSummary(BaseModel):
    """Statistical, missing-data, and outlier diagnostics for one engineering field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    field_name: str
    unit: str
    quantity_kind: str | None = None
    total_records: int
    valid_count: int
    missing_count: int
    mean: float | None = None
    sample_std: float | None = None
    minimum: float | None = None
    q25: float | None = None
    median: float | None = None
    q75: float | None = None
    maximum: float | None = None
    iqr: float | None = None
    outlier_indices_iqr: tuple[int, ...] = ()
    outlier_indices_zscore: tuple[int, ...] = ()


class DatasetIntelligenceReport(BaseModel):
    """Aggregate intelligence report across a collection of EngineeringDataset records."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    record_count: int
    field_summaries: dict[str, DatasetFieldSummary]
    assumptions: tuple[str, ...] = (
        "All values for each field are normalized to the first valid record's unit before statistics.",
        "Outliers flagged via Tukey IQR fence [Q1 - k*IQR, Q3 + k*IQR] and modified Z-score (|0.6745*(x-med)/MAD| > 3.5).",
    )


class DatasetFieldComparison(BaseModel):
    """Field-by-field statistical and compatibility comparison between two dataset collections."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    field_name: str
    compatibility: CompatibilityStatus
    left_unit: str | None = None
    right_unit: str | None = None
    mean_difference: float | None = None
    max_abs_difference: float | None = None
    note: str = ""


class DatasetComparisonReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    left_count: int
    right_count: int
    comparisons: dict[str, DatasetFieldComparison]


def summarize_dataset(
    datasets: Sequence[EngineeringDataset],
    *,
    iqr_factor: float = 1.5,
) -> DatasetIntelligenceReport:
    """Compute unit-normalized statistical summaries, missing-data counts, and outlier indices."""
    if not datasets:
        raise ValueError("datasets sequence must be non-empty.")
    if iqr_factor <= 0.0 or not math.isfinite(iqr_factor):
        raise ValueError("iqr_factor must be positive and finite.")

    all_fields: list[str] = sorted({fname for ds in datasets for fname in ds.fields})
    summaries: dict[str, DatasetFieldSummary] = {}

    for fname in all_fields:
        vals: list[float] = []
        valid_indices: list[int] = []
        missing = 0
        ref_unit: str | None = None
        ref_kind: str | None = None

        for idx, ds in enumerate(datasets):
            schema_q = ds.fields.get(fname)
            if schema_q is None:
                missing += 1
                continue
            q = schema_q.to_quantity()
            if ref_unit is None:
                ref_unit = q.unit
                ref_kind = q.quantity_kind
            else:
                q = q.to(ref_unit)
            vals.append(q.value)
            valid_indices.append(idx)

        if ref_unit is None or not vals:
            summaries[fname] = DatasetFieldSummary(
                field_name=fname,
                unit="unknown",
                total_records=len(datasets),
                valid_count=0,
                missing_count=missing,
            )
            continue

        arr = np.array(vals, dtype=np.float64)
        mean = float(np.mean(arr))
        std = float(np.std(arr, ddof=1)) if arr.size >= 2 else 0.0
        q25, med, q75 = (float(x) for x in np.quantile(arr, [0.25, 0.5, 0.75]))
        iqr = q75 - q25
        low_fence = q25 - iqr_factor * iqr
        high_fence = q75 + iqr_factor * iqr
        iqr_outliers = tuple(
            valid_indices[i] for i, v in enumerate(vals) if iqr > 0.0 and (v < low_fence or v > high_fence)
        )

        mad = float(np.median(np.abs(arr - med)))
        z_outliers: tuple[int, ...] = ()
        if mad > 0.0:
            z_outliers = tuple(
                valid_indices[i]
                for i, v in enumerate(vals)
                if abs(0.6745 * (v - med) / mad) > 3.5
            )

        summaries[fname] = DatasetFieldSummary(
            field_name=fname,
            unit=ref_unit,
            quantity_kind=ref_kind,
            total_records=len(datasets),
            valid_count=len(vals),
            missing_count=missing,
            mean=mean,
            sample_std=std,
            minimum=float(np.min(arr)),
            q25=q25,
            median=med,
            q75=q75,
            maximum=float(np.max(arr)),
            iqr=iqr,
            outlier_indices_iqr=iqr_outliers,
            outlier_indices_zscore=z_outliers,
        )

    return DatasetIntelligenceReport(record_count=len(datasets), field_summaries=summaries)


def compare_datasets(
    left: Sequence[EngineeringDataset],
    right: Sequence[EngineeringDataset],
) -> DatasetComparisonReport:
    """Compare two dataset sequences field-by-field with unit and quantity-kind checks."""
    if not left or not right:
        raise ValueError("Both left and right datasets must be non-empty.")

    left_sum = summarize_dataset(left)
    right_sum = summarize_dataset(right)
    all_fields = sorted(set(left_sum.field_summaries) | set(right_sum.field_summaries))
    comparisons: dict[str, DatasetFieldComparison] = {}

    for fname in all_fields:
        ls = left_sum.field_summaries.get(fname)
        rs = right_sum.field_summaries.get(fname)
        if ls is None or rs is None or ls.mean is None or rs.mean is None:
            comparisons[fname] = DatasetFieldComparison(
                field_name=fname,
                compatibility=CompatibilityStatus.INSUFFICIENT_INFORMATION,
                left_unit=ls.unit if ls else None,
                right_unit=rs.unit if rs else None,
                note="Field missing or has no valid numeric values in one dataset.",
            )
            continue
        if ls.quantity_kind != rs.quantity_kind:
            comparisons[fname] = DatasetFieldComparison(
                field_name=fname,
                compatibility=CompatibilityStatus.INCOMPATIBLE,
                left_unit=ls.unit,
                right_unit=rs.unit,
                note=f"Quantity kinds differ: {ls.quantity_kind} vs {rs.quantity_kind}.",
            )
            continue
        try:
            q_l = Quantity(ls.mean, ls.unit, kind=ls.quantity_kind)
            q_r_conv = Quantity(rs.mean, rs.unit, kind=rs.quantity_kind).to(ls.unit)
            outcome = (
                CompatibilityStatus.COMPATIBLE
                if ls.unit == rs.unit
                else CompatibilityStatus.CONVERSION_REQUIRED
            )
            diff = q_r_conv.value - q_l.value
            comparisons[fname] = DatasetFieldComparison(
                field_name=fname,
                compatibility=outcome,
                left_unit=ls.unit,
                right_unit=rs.unit,
                mean_difference=diff,
                max_abs_difference=abs(diff),
                note=f"Compared in left unit '{ls.unit}'.",
            )
        except Exception as exc:
            comparisons[fname] = DatasetFieldComparison(
                field_name=fname,
                compatibility=CompatibilityStatus.INCOMPATIBLE,
                left_unit=ls.unit,
                right_unit=rs.unit,
                note=str(exc),
            )

    return DatasetComparisonReport(
        left_count=len(left),
        right_count=len(right),
        comparisons=comparisons,
    )
