"""Exact rational Buckingham Pi dimensional reduction using SymPy."""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from typing import Literal

import sympy as sp  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict

from esl.core.dimensions import SI_BASE_SYMBOLS, DimensionVector
from esl.symbolic.dimensional_analyzer import DimensionedSymbol
from esl.version import ESL_PHASE4_SCHEMA_VERSION


class PiGroup(BaseModel):
    """Single dimensionless Pi group with exact rational exponents."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    exponents: dict[str, str]
    expression: str
    is_dimensionless: bool


class DimensionalAnalysisReport(BaseModel):
    """Structured report from Buckingham Pi dimensional reduction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    variables: tuple[str, ...]
    dimensional_matrix_rank: int
    null_space_dimension: int
    pi_groups: tuple[PiGroup, ...]
    repeating_variables: tuple[str, ...] | None = None
    assumptions: tuple[str, ...]


def _normalize_rational_vector(vec: list[sp.Rational]) -> list[Fraction]:
    fracs = [Fraction(int(v.p), int(v.q)) for v in vec]
    lcm_den = 1
    for f in fracs:
        lcm_den = math.lcm(lcm_den, f.denominator)
    ints = [int(f * lcm_den) for f in fracs]
    g = 0
    for val in ints:
        g = math.gcd(g, abs(val))
    if g > 1:
        ints = [val // g for val in ints]
    # Deterministic sign: first non-zero entry positive
    for val in ints:
        if val != 0:
            if val < 0:
                ints = [-x for x in ints]
            break
    return [Fraction(val) for val in ints]


def compute_buckingham_pi(
    variables: Sequence[DimensionedSymbol],
    *,
    repeating_variables: Sequence[str] | None = None,
) -> DimensionalAnalysisReport:
    """Compute a complete set of independent dimensionless Pi groups via exact rational linear algebra."""
    if not variables:
        raise ValueError("At least one variable must be provided.")
    if len(variables) > 32:
        raise ValueError(f"Too many variables ({len(variables)}); maximum supported is 32.")
    var_names = tuple(v.symbol for v in variables)
    if len(set(var_names)) != len(var_names):
        raise ValueError("Variable symbols must be unique.")

    dim_vectors = [v.dim_vector() for v in variables]
    rows: list[list[sp.Rational]] = []
    for sym in SI_BASE_SYMBOLS:
        row: list[sp.Rational] = []
        for dv in dim_vectors:
            f = getattr(dv, sym)
            row.append(sp.Rational(f.numerator, f.denominator))
        rows.append(row)

    mat = sp.Matrix(rows)
    rank = int(mat.rank())
    n_vars = len(variables)
    null_dim = n_vars - rank

    basis_vectors: list[list[sp.Rational]] = []
    rep_tuple: tuple[str, ...] | None = None

    if repeating_variables is not None:
        rep_tuple = tuple(repeating_variables)
        if len(rep_tuple) != rank:
            raise ValueError(
                f"Expected {rank} repeating variables (matching dimensional rank), got {len(rep_tuple)}."
            )
        name_to_idx = {name: idx for idx, name in enumerate(var_names)}
        for rname in rep_tuple:
            if rname not in name_to_idx:
                raise KeyError(f"Repeating variable '{rname}' not found in variables.")
        rep_indices = [name_to_idx[rname] for rname in rep_tuple]
        non_rep_indices = [idx for idx in range(n_vars) if idx not in rep_indices]

        rep_sub = mat[:, rep_indices]
        if int(rep_sub.rank()) != rank:
            raise ValueError(
                f"Selected repeating variables {rep_tuple} are dimensionally dependent (rank < {rank})."
            )
        for non_idx in non_rep_indices:
            rhs = -mat[:, non_idx]
            # Solve rep_sub * x = rhs in least-squares/exact sense (full column rank -> unique solution)
            sol = (rep_sub.T * rep_sub).LUsolve(rep_sub.T * rhs)
            full_vec = [sp.Rational(0)] * n_vars
            for r_pos, var_idx in enumerate(rep_indices):
                full_vec[var_idx] = sp.Rational(sol[r_pos, 0])
            full_vec[non_idx] = sp.Rational(1)
            basis_vectors.append(full_vec)
    else:
        nullspace = mat.nullspace()
        for col in nullspace:
            basis_vectors.append([sp.Rational(col[i, 0]) for i in range(n_vars)])

    pi_groups: list[PiGroup] = []
    for idx, raw_vec in enumerate(basis_vectors, start=1):
        norm_fracs = _normalize_rational_vector(raw_vec)
        # Verify exact dimensionlessness across all 7 SI dimensions
        combined_dim = DimensionVector()
        for dv, exp in zip(dim_vectors, norm_fracs, strict=True):
            if exp != 0:
                combined_dim = combined_dim * (dv ** exp)
        is_dimless = combined_dim.is_dimensionless
        if not is_dimless:
            raise RuntimeError("Internal Buckingham Pi error: generated group is not dimensionless.")

        exp_map = {name: str(exp) for name, exp in zip(var_names, norm_fracs, strict=True)}
        terms = [
            f"{name}^{exp}"
            for name, exp in zip(var_names, norm_fracs, strict=True)
            if exp != 0
        ]
        pi_groups.append(
            PiGroup(
                name=f"Pi_{idx}",
                exponents=exp_map,
                expression=" * ".join(terms) if terms else "1",
                is_dimensionless=is_dimless,
            )
        )

    return DimensionalAnalysisReport(
        variables=var_names,
        dimensional_matrix_rank=rank,
        null_space_dimension=null_dim,
        pi_groups=tuple(pi_groups),
        repeating_variables=rep_tuple,
        assumptions=(
            "Exact rational linear algebra over the 7 SI base dimensions.",
            "Generated dimensionless bases are not unique; alternative bases span the same null space.",
            "Dimensional independence does not establish physical causality or empirical validity.",
        ),
    )
