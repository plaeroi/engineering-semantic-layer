"""Numerical diagnostics: condition numbers, residuals, errors, and precision loss."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict


def _to_finite_array(raw: Any, *, ndim: int | None = None) -> np.ndarray:
    arr = np.asarray(raw, dtype=np.float64)
    if arr.size == 0:
        raise ValueError("Input array must be non-empty.")
    if ndim is not None and arr.ndim != ndim:
        raise ValueError(f"Expected {ndim}D array, got {arr.ndim}D.")
    if not np.all(np.isfinite(arr)):
        raise ValueError("Input array contains non-finite values (NaN or Inf).")
    return arr


class NumericalDiagnosticReport(BaseModel):
    """Immutable numerical error and tolerance diagnostic report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    actual: float
    expected: float
    abs_error: float
    rel_error: float | None
    scale_aware_tol: float
    within_tolerance: bool
    estimated_precision_loss_digits: float | None = None
    assumptions: tuple[str, ...] = (
        "IEEE 754 binary64 (~15.95 decimal digits of significand precision).",
        "Scale-aware tolerance computed as abs_tol + rel_tol * max(|actual|, |expected|).",
    )


class MatrixConditioningReport(BaseModel):
    """Immutable conditioning, rank, and sensitivity diagnostics for a 2D matrix."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    shape: tuple[int, int]
    condition_number_2: float
    condition_number_inf: float
    rank: int
    singular_values: tuple[float, ...]
    determinant: float | None = None
    estimated_precision_loss_digits: float
    is_well_conditioned: bool
    residual_norm_2: float | None = None
    relative_residual: float | None = None
    assumptions: tuple[str, ...] = (
        "Condition number kappa_2 = sigma_max / sigma_min in IEEE 754 float64.",
        "Estimated decimal digit loss ~ log10(kappa_2) for linear solves.",
    )
    limitations: tuple[str, ...] = (
        "Well-conditioned threshold (kappa_2 < 1e12) is a numerical heuristic, not a physical guarantee.",
    )


def compute_error_metrics(
    actual: float,
    expected: float,
    *,
    rel_tol: float = 1e-9,
    abs_tol: float = 0.0,
) -> NumericalDiagnosticReport:
    """Compute absolute error, relative error, scale-aware tolerance, and precision loss."""
    if not (math.isfinite(actual) and math.isfinite(expected)):
        raise ValueError("actual and expected must be finite.")
    if rel_tol < 0.0 or abs_tol < 0.0:
        raise ValueError("Tolerances must be non-negative.")
    abs_err = abs(actual - expected)
    scale = max(abs(actual), abs(expected))
    rel_err = abs_err / abs(expected) if expected != 0.0 else None
    tol = abs_tol + rel_tol * scale
    loss_digits: float | None = None
    if rel_err is not None and rel_err > 0.0:
        loss_digits = max(0.0, 15.95 + math.log10(rel_err))
    return NumericalDiagnosticReport(
        actual=float(actual),
        expected=float(expected),
        abs_error=abs_err,
        rel_error=rel_err,
        scale_aware_tol=tol,
        within_tolerance=abs_err <= tol,
        estimated_precision_loss_digits=loss_digits,
    )


def diagnose_matrix_conditioning(
    matrix: Any,
    *,
    cond_threshold: float = 1e12,
) -> MatrixConditioningReport:
    """Compute 2-norm/inf-norm condition numbers, singular values, rank, and digit loss."""
    arr = _to_finite_array(matrix, ndim=2)
    m, n = arr.shape
    if m > 512 or n > 512:
        raise ValueError("Matrix dimensions exceed bound (max 512x512).")
    svals = np.linalg.svd(arr, compute_uv=False)
    s_max = float(svals[0])
    s_min = float(svals[-1])
    cond2 = float("inf") if s_min == 0.0 else s_max / s_min
    cond_inf = float(np.linalg.cond(arr, p=np.inf)) if m == n else cond2
    rank = int(np.linalg.matrix_rank(arr))
    det = float(np.linalg.det(arr)) if m == n else None
    loss = math.log10(cond2) if math.isfinite(cond2) and cond2 >= 1.0 else 16.0
    return MatrixConditioningReport(
        shape=(m, n),
        condition_number_2=cond2 if math.isfinite(cond2) else 1e300,
        condition_number_inf=cond_inf if math.isfinite(cond_inf) else 1e300,
        rank=rank,
        singular_values=tuple(float(v) for v in svals),
        determinant=det,
        estimated_precision_loss_digits=min(16.0, max(0.0, loss)),
        is_well_conditioned=math.isfinite(cond2) and cond2 < cond_threshold,
    )


def diagnose_linear_system(
    matrix: Any,
    x: Any,
    b: Any,
    *,
    cond_threshold: float = 1e12,
) -> MatrixConditioningReport:
    """Diagnose conditioning and residual ||Ax - b||_2 for a linear system Ax = b."""
    a_arr = _to_finite_array(matrix, ndim=2)
    x_arr = _to_finite_array(x, ndim=1)
    b_arr = _to_finite_array(b, ndim=1)
    if a_arr.shape[0] != b_arr.shape[0] or a_arr.shape[1] != x_arr.shape[0]:
        raise ValueError("Incompatible shapes for A, x, b in Ax = b.")
    base = diagnose_matrix_conditioning(a_arr, cond_threshold=cond_threshold)
    res = a_arr @ x_arr - b_arr
    res_norm = float(np.linalg.norm(res))
    b_norm = float(np.linalg.norm(b_arr))
    rel_res = res_norm / b_norm if b_norm > 0.0 else res_norm
    return base.model_copy(
        update={
            "residual_norm_2": res_norm,
            "relative_residual": rel_res,
        }
    )
