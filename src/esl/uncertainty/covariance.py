"""Unit-aware covariance and correlation matrix validation and conversions."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from esl.core.units import convert_value, parse_unit
from esl.uncertainty.models import _check_finite_float
from esl.version import ESL_PHASE4_SCHEMA_VERSION


def _validate_square_matrix(raw: Any, n: int) -> tuple[tuple[float, ...], ...]:
    if isinstance(raw, np.ndarray):
        raw = raw.tolist()
    if not isinstance(raw, (list, tuple)) or len(raw) != n:
        raise ValueError(f"Expected {n}x{n} square matrix.")
    rows: list[tuple[float, ...]] = []
    for row in raw:
        if not isinstance(row, (list, tuple)) or len(row) != n:
            raise ValueError(f"Expected {n}x{n} square matrix.")
        rows.append(tuple(_check_finite_float(val) for val in row))
    return tuple(rows)


class CovarianceMatrix(BaseModel):
    """Immutable, unit-aware, positive-semidefinite covariance matrix."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    variable_names: tuple[str, ...]
    units: tuple[str, ...]
    matrix: tuple[tuple[float, ...], ...]

    @field_validator("variable_names")
    @classmethod
    def _validate_names(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if not v or any(not name.strip() for name in v) or len(set(v)) != len(v):
            raise ValueError("variable_names must be non-empty and unique.")
        return v

    @field_validator("units")
    @classmethod
    def _validate_units(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        out: list[str] = []
        for u in v:
            info = parse_unit(u)
            if info.is_offset:
                raise ValueError(f"Affine unit '{u}' cannot be used in a covariance matrix.")
            out.append(info.canonical_name)
        return tuple(out)

    @field_validator("matrix", mode="before")
    @classmethod
    def _parse_matrix(cls, v: Any) -> tuple[tuple[float, ...], ...]:
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)) or len(v) == 0:
            raise ValueError("Covariance matrix must be a non-empty 2D sequence.")
        return _validate_square_matrix(v, len(v))

    @model_validator(mode="after")
    def _validate_covariance_invariants(self) -> CovarianceMatrix:
        n = len(self.variable_names)
        if len(self.units) != n:
            raise ValueError(f"units length ({len(self.units)}) must match variable_names ({n}).")
        if len(self.matrix) != n:
            raise ValueError(f"matrix shape must be {n}x{n}.")
        arr = np.array(self.matrix, dtype=np.float64)
        max_abs = float(np.max(np.abs(arr)))
        if max_abs > 0.0:
            if float(np.max(np.abs(arr - arr.T))) > 1e-9 * max_abs:
                raise ValueError("Covariance matrix must be symmetric.")
            diag = np.diag(arr)
            if np.any(diag < 0.0):
                raise ValueError("Covariance matrix diagonal variances must be non-negative.")
            sym = 0.5 * (arr + arr.T)
            eigvals = np.linalg.eigvalsh(sym)
            if float(np.min(eigvals)) < -1e-10 * max_abs:
                raise ValueError(
                    f"Covariance matrix is not positive semidefinite (min eigenvalue={float(np.min(eigvals)):.3e})."
                )
        return self

    def to_numpy(self) -> np.ndarray:
        """Return a fresh float64 (n, n) NumPy copy."""
        return np.array(self.matrix, dtype=np.float64, copy=True)

    def standard_uncertainties(self) -> tuple[float, ...]:
        """Return sqrt(diag(Sigma)) for each variable."""
        return tuple(math.sqrt(max(0.0, float(v))) for v in np.diag(self.to_numpy()))

    def normalize_to_units(self, target_units: Sequence[str]) -> CovarianceMatrix:
        """Convert covariance entries to `target_units`."""
        if len(target_units) != len(self.variable_names):
            raise ValueError("target_units length must match variable_names.")
        scales = np.array(
            [convert_value(1.0, u_src, u_dst)[0] for u_src, u_dst in zip(self.units, target_units, strict=True)],
            dtype=np.float64,
        )
        scaled = self.to_numpy() * np.outer(scales, scales)
        return CovarianceMatrix(
            variable_names=self.variable_names,
            units=tuple(parse_unit(u).canonical_name for u in target_units),
            matrix=_validate_square_matrix(scaled, len(self.variable_names)),
        )

    def to_correlation_matrix(self) -> CorrelationMatrix:
        """Convert covariance matrix to CorrelationMatrix (requires strictly positive variances)."""
        stds = np.array(self.standard_uncertainties(), dtype=np.float64)
        if np.any(stds == 0.0):
            raise ValueError("Cannot compute correlation matrix when any variable has zero variance.")
        corr = self.to_numpy() / np.outer(stds, stds)
        corr = np.clip(0.5 * (corr + corr.T), -1.0, 1.0)
        np.fill_diagonal(corr, 1.0)
        return CorrelationMatrix(
            variable_names=self.variable_names,
            matrix=_validate_square_matrix(corr, len(self.variable_names)),
        )


class CorrelationMatrix(BaseModel):
    """Immutable, validated correlation matrix with unit diagonal and entries in [-1, 1]."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    variable_names: tuple[str, ...]
    matrix: tuple[tuple[float, ...], ...]

    @field_validator("variable_names")
    @classmethod
    def _validate_names(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if not v or any(not name.strip() for name in v) or len(set(v)) != len(v):
            raise ValueError("variable_names must be non-empty and unique.")
        return v

    @field_validator("matrix", mode="before")
    @classmethod
    def _parse_matrix(cls, v: Any) -> tuple[tuple[float, ...], ...]:
        if isinstance(v, np.ndarray):
            v = v.tolist()
        if not isinstance(v, (list, tuple)) or len(v) == 0:
            raise ValueError("Correlation matrix must be a non-empty 2D sequence.")
        return _validate_square_matrix(v, len(v))

    @model_validator(mode="after")
    def _validate_correlation_invariants(self) -> CorrelationMatrix:
        n = len(self.variable_names)
        if len(self.matrix) != n:
            raise ValueError(f"Correlation matrix shape must be {n}x{n}.")
        arr = np.array(self.matrix, dtype=np.float64)
        if float(np.max(np.abs(arr - arr.T))) > 1e-9:
            raise ValueError("Correlation matrix must be symmetric.")
        if np.any(arr < -1.0 - 1e-12) or np.any(arr > 1.0 + 1e-12):
            raise ValueError("Correlation coefficients must lie in [-1, 1].")
        if float(np.max(np.abs(np.diag(arr) - 1.0))) > 1e-9:
            raise ValueError("Correlation matrix diagonal entries must equal 1.")
        eigvals = np.linalg.eigvalsh(0.5 * (arr + arr.T))
        if float(np.min(eigvals)) < -1e-10:
            raise ValueError("Correlation matrix must be positive semidefinite.")
        return self

    def to_numpy(self) -> np.ndarray:
        return np.array(self.matrix, dtype=np.float64, copy=True)

    def to_covariance_matrix(
        self,
        standard_uncertainties: Sequence[float],
        units: Sequence[str],
    ) -> CovarianceMatrix:
        """Construct a CovarianceMatrix Sigma = diag(sigma) @ R @ diag(sigma)."""
        n = len(self.variable_names)
        if len(standard_uncertainties) != n or len(units) != n:
            raise ValueError("standard_uncertainties and units must match variable_names length.")
        stds = np.array([_check_finite_float(s, allow_negative=False) for s in standard_uncertainties])
        cov = self.to_numpy() * np.outer(stds, stds)
        return CovarianceMatrix(
            variable_names=self.variable_names,
            units=tuple(parse_unit(u).canonical_name for u in units),
            matrix=_validate_square_matrix(cov, n),
        )
