"""Engineering mathematics: decompositions, eigenvalues, interpolation, integration, and solvers."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict
from scipy import integrate, interpolate, linalg, optimize  # type: ignore[import-untyped]

from esl.math.diagnostics import (
    MatrixConditioningReport,
    _to_finite_array,
    diagnose_linear_system,
    diagnose_matrix_conditioning,
)


class DecompositionResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    method: Literal["lu", "qr", "svd", "cholesky"]
    factors: dict[str, list[list[float]] | list[float]]
    reconstruction_error: float
    conditioning: MatrixConditioningReport


class EigenAnalysisResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    is_symmetric: bool
    eigenvalues_real: tuple[float, ...]
    eigenvalues_imag: tuple[float, ...]
    eigenvectors_real: list[list[float]] | None = None


class LinearSolveResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    solution: tuple[float, ...]
    diagnostics: MatrixConditioningReport


class InterpolationResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    method: Literal["linear", "cubic"]
    x_query: tuple[float, ...]
    y_interp: tuple[float, ...]
    assumptions: tuple[str, ...] = (
        "Strictly increasing x coordinates with no extrapolation outside [x_min, x_max].",
    )


class IntegrationResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    method: Literal["trapezoid", "simpson", "quad"]
    integral: float
    estimated_abs_error: float | None = None


class RootSolveResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    root: float
    residual: float
    converged: bool
    iterations: int


def lu_decompose(matrix: Any) -> DecompositionResult:
    arr = _to_finite_array(matrix, ndim=2)
    if arr.shape[0] != arr.shape[1]:
        raise ValueError("LU decomposition requires a square matrix.")
    p, l_mat, u_mat = linalg.lu(arr)
    err = float(np.max(np.abs(p @ l_mat @ u_mat - arr)))
    return DecompositionResult(
        method="lu",
        factors={"P": p.tolist(), "L": l_mat.tolist(), "U": u_mat.tolist()},
        reconstruction_error=err,
        conditioning=diagnose_matrix_conditioning(arr),
    )


def qr_decompose(matrix: Any) -> DecompositionResult:
    arr = _to_finite_array(matrix, ndim=2)
    q_mat, r_mat = linalg.qr(arr, mode="economic")
    err = float(np.max(np.abs(q_mat @ r_mat - arr)))
    return DecompositionResult(
        method="qr",
        factors={"Q": q_mat.tolist(), "R": r_mat.tolist()},
        reconstruction_error=err,
        conditioning=diagnose_matrix_conditioning(arr),
    )


def svd_decompose(matrix: Any) -> DecompositionResult:
    arr = _to_finite_array(matrix, ndim=2)
    u_mat, s_vec, vt_mat = linalg.svd(arr, full_matrices=False)
    err = float(np.max(np.abs((u_mat * s_vec) @ vt_mat - arr)))
    return DecompositionResult(
        method="svd",
        factors={"U": u_mat.tolist(), "S": s_vec.tolist(), "Vt": vt_mat.tolist()},
        reconstruction_error=err,
        conditioning=diagnose_matrix_conditioning(arr),
    )


def cholesky_decompose(matrix: Any) -> DecompositionResult:
    arr = _to_finite_array(matrix, ndim=2)
    if arr.shape[0] != arr.shape[1]:
        raise ValueError("Cholesky decomposition requires a square matrix.")
    max_abs = float(np.max(np.abs(arr)))
    if max_abs > 0.0 and float(np.max(np.abs(arr - arr.T))) > 1e-9 * max_abs:
        raise ValueError("Cholesky decomposition requires a symmetric matrix.")
    l_mat = linalg.cholesky(0.5 * (arr + arr.T), lower=True)
    err = float(np.max(np.abs(l_mat @ l_mat.T - arr)))
    return DecompositionResult(
        method="cholesky",
        factors={"L": l_mat.tolist()},
        reconstruction_error=err,
        conditioning=diagnose_matrix_conditioning(arr),
    )


def eigen_analysis(matrix: Any) -> EigenAnalysisResult:
    arr = _to_finite_array(matrix, ndim=2)
    if arr.shape[0] != arr.shape[1]:
        raise ValueError("Eigenvalue analysis requires a square matrix.")
    if arr.shape[0] > 256:
        raise ValueError("Matrix exceeds 256x256 bound.")
    max_abs = float(np.max(np.abs(arr)))
    is_sym = max_abs == 0.0 or float(np.max(np.abs(arr - arr.T))) <= 1e-9 * max_abs
    if is_sym:
        vals, vecs = np.linalg.eigh(0.5 * (arr + arr.T))
        return EigenAnalysisResult(
            is_symmetric=True,
            eigenvalues_real=tuple(float(v) for v in vals),
            eigenvalues_imag=tuple(0.0 for _ in vals),
            eigenvectors_real=vecs.tolist(),
        )
    vals_c = np.linalg.eigvals(arr)
    return EigenAnalysisResult(
        is_symmetric=False,
        eigenvalues_real=tuple(float(v.real) for v in vals_c),
        eigenvalues_imag=tuple(float(v.imag) for v in vals_c),
        eigenvectors_real=None,
    )


def solve_linear_system(matrix: Any, rhs: Any) -> LinearSolveResult:
    a_arr = _to_finite_array(matrix, ndim=2)
    b_arr = _to_finite_array(rhs, ndim=1)
    if a_arr.shape[0] != a_arr.shape[1] or a_arr.shape[0] != b_arr.shape[0]:
        raise ValueError("solve_linear_system requires square A (n x n) and vector b (n).")
    cond = diagnose_matrix_conditioning(a_arr)
    if cond.rank < a_arr.shape[0]:
        raise ValueError("Matrix is singular; linear system has no unique solution.")
    x_arr = linalg.solve(a_arr, b_arr)
    if not np.all(np.isfinite(x_arr)):
        raise ValueError("Linear solve produced non-finite solution.")
    diag = diagnose_linear_system(a_arr, x_arr, b_arr)
    return LinearSolveResult(
        solution=tuple(float(v) for v in x_arr),
        diagnostics=diag,
    )


def interpolate_1d(
    x: Sequence[float],
    y: Sequence[float],
    x_query: Sequence[float],
    *,
    method: Literal["linear", "cubic"] = "linear",
) -> InterpolationResult:
    x_arr = _to_finite_array(x, ndim=1)
    y_arr = _to_finite_array(y, ndim=1)
    q_arr = _to_finite_array(x_query, ndim=1)
    if x_arr.size != y_arr.size or x_arr.size < 2:
        raise ValueError("x and y must have identical length >= 2.")
    if np.any(np.diff(x_arr) <= 0.0):
        raise ValueError("x coordinates must be strictly increasing.")
    if float(np.min(q_arr)) < float(x_arr[0]) or float(np.max(q_arr)) > float(x_arr[-1]):
        raise ValueError("Query points lie outside [x_min, x_max]; silent extrapolation is rejected.")
    if method == "cubic":
        if x_arr.size < 4:
            raise ValueError("Cubic spline interpolation requires at least 4 data points.")
        cs = interpolate.CubicSpline(x_arr, y_arr, bc_type="not-a-knot")
        y_q = cs(q_arr)
    else:
        y_q = np.interp(q_arr, x_arr, y_arr)
    return InterpolationResult(
        method=method,
        x_query=tuple(float(v) for v in q_arr),
        y_interp=tuple(float(v) for v in y_q),
    )


def integrate_samples(
    x: Sequence[float],
    y: Sequence[float],
    *,
    method: Literal["trapezoid", "simpson"] = "trapezoid",
) -> IntegrationResult:
    x_arr = _to_finite_array(x, ndim=1)
    y_arr = _to_finite_array(y, ndim=1)
    if x_arr.size != y_arr.size or x_arr.size < 2:
        raise ValueError("x and y must have identical length >= 2.")
    if np.any(np.diff(x_arr) <= 0.0):
        raise ValueError("x coordinates must be strictly increasing.")
    if method == "simpson":
        if x_arr.size < 3:
            raise ValueError("Simpson integration requires at least 3 points.")
        val = float(integrate.simpson(y_arr, x=x_arr))
    else:
        val = float(integrate.trapezoid(y_arr, x=x_arr))
    return IntegrationResult(method=method, integral=val)


def integrate_callable(
    func: Callable[[float], float],
    a: float,
    b: float,
) -> IntegrationResult:
    if not (math.isfinite(a) and math.isfinite(b)):
        raise ValueError("Integration bounds must be finite.")
    val, err = integrate.quad(func, a, b)
    if not math.isfinite(val):
        raise ValueError("Numerical integration returned non-finite result.")
    return IntegrationResult(method="quad", integral=float(val), estimated_abs_error=float(err))


def solve_nonlinear_root(
    func: Callable[[float], float],
    a: float,
    b: float,
    *,
    xtol: float = 1e-12,
) -> RootSolveResult:
    if not (math.isfinite(a) and math.isfinite(b)) or a >= b:
        raise ValueError("Bracket [a, b] must satisfy finite a < b.")
    res = optimize.root_scalar(func, bracket=(a, b), method="brentq", xtol=xtol)
    root = float(res.root)
    return RootSolveResult(
        root=root,
        residual=abs(float(func(root))),
        converged=bool(res.converged),
        iterations=int(res.iterations),
    )
