"""Restricted, AST-based symbolic dimensional analysis engine (zero eval/exec)."""

from __future__ import annotations

import ast
import math
from collections.abc import Mapping
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, ConfigDict

from esl.core.diagnostics import (
    DiagnosticCode,
    DimensionalMismatchError,
    Severity,
    ValidationIssue,
)
from esl.core.dimensions import DIMENSIONLESS, SI_BASE_SYMBOLS, DimensionVector
from esl.version import ESL_PHASE4_SCHEMA_VERSION

_MAX_AST_NODES = 200
_MAX_AST_DEPTH = 64
_MAX_EXPRESSION_LENGTH = 1000
_MAX_EXPONENT_MAGNITUDE = 1000
_MAX_EXPONENT_DENOMINATOR = 1000
_MAX_SYMBOLS = 64
_ALLOWED_FUNCS = frozenset({"sin", "cos", "tan", "exp", "log", "ln", "sqrt", "abs"})


class DimensionedSymbol(BaseModel):
    """Named engineering symbol with an explicit SI DimensionVector."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    dimension: dict[str, str]
    quantity_kind: str | None = None
    description: str = ""

    @classmethod
    def create(
        cls,
        symbol: str,
        dimension: DimensionVector,
        *,
        quantity_kind: str | None = None,
        description: str = "",
    ) -> DimensionedSymbol:
        if not symbol.isidentifier():
            raise ValueError(f"Symbol '{symbol}' must be a valid identifier.")
        return cls(
            symbol=symbol,
            dimension=dimension.to_dict(),
            quantity_kind=quantity_kind,
            description=description,
        )

    def dim_vector(self) -> DimensionVector:
        return DimensionVector.from_mapping(self.dimension)


SymbolicQuantity = DimensionedSymbol


class EquationValidationReport(BaseModel):
    """Structured report for symbolic dimensional expression or equation validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.4.0"] = ESL_PHASE4_SCHEMA_VERSION
    expression: str
    is_dimensionally_consistent: bool
    resulting_dimension: dict[str, str] | None = None
    issues: tuple[ValidationIssue, ...] = ()
    note: str = "Dimensional consistency does not establish physical or empirical correctness."


def _bound_exponent(exp: Fraction) -> Fraction:
    if abs(exp) > _MAX_EXPONENT_MAGNITUDE or exp.denominator > _MAX_EXPONENT_DENOMINATOR:
        raise ValueError(
            f"Symbolic exponent {exp} exceeds bounds (|exp| <= {_MAX_EXPONENT_MAGNITUDE}, "
            f"denominator <= {_MAX_EXPONENT_DENOMINATOR})."
        )
    return exp


def _bound_dimension_vector(dv: DimensionVector) -> DimensionVector:
    for sym in SI_BASE_SYMBOLS:
        _bound_exponent(getattr(dv, sym))
    return dv


def _check_ast_depth(node: ast.AST, depth: int = 0) -> None:
    if depth > _MAX_AST_DEPTH:
        raise ValueError(f"Expression exceeds maximum AST nesting depth ({_MAX_AST_DEPTH}).")
    for child in ast.iter_child_nodes(node):
        _check_ast_depth(child, depth + 1)


def _extract_constant_exponent(node: ast.AST) -> Fraction:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return _bound_exponent(-_extract_constant_exponent(node.operand))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _bound_exponent(_extract_constant_exponent(node.operand))
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(
        node.value, bool
    ):
        fval = float(node.value)
        if not math.isfinite(fval):
            raise ValueError("Exponent must be finite.")
        return _bound_exponent(Fraction(fval).limit_denominator(_MAX_EXPONENT_DENOMINATOR))
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Div)
        and isinstance(node.left, ast.Constant)
        and isinstance(node.right, ast.Constant)
        and isinstance(node.left.value, int)
        and not isinstance(node.left.value, bool)
        and isinstance(node.right.value, int)
        and not isinstance(node.right.value, bool)
        and node.right.value != 0
    ):
        return _bound_exponent(Fraction(node.left.value, node.right.value))
    raise DimensionalMismatchError("Symbolic exponent must be a dimensionless rational/numeric constant.")


class SymbolicDimensionAnalyzer:
    """Safe AST-based dimensional analyzer for engineering equations and expressions."""

    def evaluate_dimension(
        self,
        expression: str,
        symbols: Mapping[str, DimensionedSymbol],
    ) -> DimensionVector:
        """Evaluate the SI DimensionVector of an expression string without executing code."""
        if len(symbols) > _MAX_SYMBOLS:
            raise ValueError(f"Symbol table exceeds maximum size ({_MAX_SYMBOLS}).")
        if len(expression) > _MAX_EXPRESSION_LENGTH:
            raise ValueError(
                f"Expression exceeds maximum character length ({_MAX_EXPRESSION_LENGTH})."
            )
        try:
            tree = ast.parse(expression.strip(), mode="eval")
        except SyntaxError as exc:
            raise ValueError(f"Invalid expression syntax: {exc}") from exc

        nodes = list(ast.walk(tree))
        if len(nodes) > _MAX_AST_NODES:
            raise ValueError(f"Expression exceeds maximum AST node limit ({_MAX_AST_NODES}).")
        _check_ast_depth(tree.body)

        return self._eval_node(tree.body, symbols)

    def _eval_node(
        self,
        node: ast.AST,
        symbols: Mapping[str, DimensionedSymbol],
    ) -> DimensionVector:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError(f"Unsupported constant type in expression: {type(node.value).__name__}.")
            try:
                fval = float(node.value)
            except OverflowError as exc:
                raise ValueError("Numeric constant exceeds finite float64 range.") from exc
            if not math.isfinite(fval):
                raise ValueError("Non-finite constant in expression.")
            return DIMENSIONLESS

        if isinstance(node, ast.Name):
            sym = symbols.get(node.id)
            if sym is None:
                raise KeyError(f"Undefined symbol '{node.id}' in dimensional expression.")
            return sym.dim_vector()

        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, (ast.UAdd, ast.USub)):
                return self._eval_node(node.operand, symbols)
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}.")

        if isinstance(node, ast.BinOp):
            left = self._eval_node(node.left, symbols)
            if isinstance(node.op, ast.Pow):
                exp = _extract_constant_exponent(node.right)
                return _bound_dimension_vector(left ** exp)
            right = self._eval_node(node.right, symbols)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                if left != right:
                    raise DimensionalMismatchError(
                        f"Dimensional mismatch in addition/subtraction: "
                        f"{left.format_si()} vs {right.format_si()}."
                    )
                return left
            if isinstance(node.op, ast.Mult):
                return _bound_dimension_vector(left * right)
            if isinstance(node.op, ast.Div):
                return _bound_dimension_vector(left / right)
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}.")

        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
                raise ValueError("Unsupported function call in symbolic dimensional expression.")
            if len(node.args) != 1 or node.keywords:
                raise ValueError(f"Function '{node.func.id}' expects exactly 1 positional argument.")
            arg_dim = self._eval_node(node.args[0], symbols)
            fname = node.func.id
            if fname == "abs":
                return arg_dim
            if fname == "sqrt":
                return _bound_dimension_vector(arg_dim ** Fraction(1, 2))
            # sin, cos, tan, exp, log, ln require dimensionless argument
            if not arg_dim.is_dimensionless:
                raise DimensionalMismatchError(
                    f"Function '{fname}' requires a dimensionless argument, got {arg_dim.format_si()}."
                )
            return DIMENSIONLESS

        raise ValueError(f"Unsupported expression construct: {type(node).__name__}.")

    def validate_equation(
        self,
        equation: str,
        symbols: Mapping[str, DimensionedSymbol],
    ) -> EquationValidationReport:
        """Validate dimensional consistency of an equation 'LHS = RHS' or single expression."""
        if "=" in equation:
            parts = equation.split("=")
            if len(parts) != 2:
                return EquationValidationReport(
                    expression=equation,
                    is_dimensionally_consistent=False,
                    issues=(
                        ValidationIssue(
                            code="symbolic.invalid_equation",
                            severity=Severity.ERROR,
                            message="Equation must contain exactly one '=' separating LHS and RHS.",
                        ),
                    ),
                )
            lhs_str, rhs_str = parts[0].strip(), parts[1].strip()
            try:
                lhs_dim = self.evaluate_dimension(lhs_str, symbols)
                rhs_dim = self.evaluate_dimension(rhs_str, symbols)
            except Exception as exc:
                return EquationValidationReport(
                    expression=equation,
                    is_dimensionally_consistent=False,
                    issues=(
                        ValidationIssue(
                            code=DiagnosticCode.DIMENSION_MISMATCH.value,
                            severity=Severity.ERROR,
                            message=str(exc),
                        ),
                    ),
                )
            if lhs_dim != rhs_dim:
                return EquationValidationReport(
                    expression=equation,
                    is_dimensionally_consistent=False,
                    issues=(
                        ValidationIssue(
                            code=DiagnosticCode.DIMENSION_MISMATCH.value,
                            severity=Severity.ERROR,
                            message=(
                                f"Equation dimensions do not balance: LHS ({lhs_dim.format_si()}) "
                                f"!= RHS ({rhs_dim.format_si()})."
                            ),
                            expected_condition=lhs_dim.format_si(),
                            actual_condition=rhs_dim.format_si(),
                        ),
                    ),
                )
            return EquationValidationReport(
                expression=equation,
                is_dimensionally_consistent=True,
                resulting_dimension=lhs_dim.to_dict(),
            )

        try:
            dim = self.evaluate_dimension(equation, symbols)
            return EquationValidationReport(
                expression=equation,
                is_dimensionally_consistent=True,
                resulting_dimension=dim.to_dict(),
            )
        except Exception as exc:
            return EquationValidationReport(
                expression=equation,
                is_dimensionally_consistent=False,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.DIMENSION_MISMATCH.value,
                        severity=Severity.ERROR,
                        message=str(exc),
                    ),
                ),
            )
