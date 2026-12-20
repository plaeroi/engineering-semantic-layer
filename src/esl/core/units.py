"""Pint-backed UnitEngine with explicit affine vs. differential unit semantics."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import pint

from esl.core.diagnostics import Severity, UnitConversionError, ValidationIssue
from esl.core.dimensions import DimensionVector

# Single canonical Pint UnitRegistry encapsulated inside esl.core.units.
_UREG: pint.UnitRegistry[float] = pint.UnitRegistry(autoconvert_offset_to_baseunit=False)
_UREG.define("delta_K = kelvin")

_PINT_DIM_MAP: dict[str, str] = {
    "[mass]": "M",
    "[length]": "L",
    "[time]": "T",
    "[current]": "I",
    "[temperature]": "Theta",
    "[substance]": "N",
    "[luminosity]": "J",
}


@dataclass(frozen=True, slots=True)
class UnitInfo:
    """Normalized metadata for a parsed physical unit."""

    canonical_name: str
    symbol: str
    dimension: DimensionVector
    is_offset: bool


def _pint_dim_to_vector(dimensionality: Mapping[str, Any]) -> DimensionVector:
    kwargs: dict[str, Fraction] = {}
    for pint_key, exp in dimensionality.items():
        si_sym = _PINT_DIM_MAP.get(pint_key)
        if si_sym is None:
            raise UnitConversionError(
                f"Unsupported Pint base dimension '{pint_key}'.",
                issue=ValidationIssue(
                    code="unit.unsupported_dimension",
                    severity=Severity.ERROR,
                    message=f"Unsupported Pint base dimension '{pint_key}'.",
                ),
            )
        kwargs[si_sym] = Fraction(exp).limit_denominator(10_000)
    return DimensionVector.from_mapping(kwargs)


def _is_offset_unit(unit: pint.Unit) -> bool:
    """Return True if the unit is an affine/offset unit (e.g. degC, degF)."""
    try:
        # Pint marks offset units in its _units dict via converters with offset != 0
        for unit_name in unit._units:
            unit_def = _UREG._units.get(unit_name)
            if unit_def is not None and not unit_def.is_multiplicative:
                return True
    except Exception:
        return False
    return False


def parse_unit(unit_str: str) -> UnitInfo:
    """Parse and normalize a unit expression using the canonical ESL UnitRegistry."""
    if not isinstance(unit_str, str) or not unit_str.strip():
        raise UnitConversionError(
            "Unit string must be a non-empty string.",
            issue=ValidationIssue(
                code="unit.empty",
                severity=Severity.ERROR,
                message="Unit string must be a non-empty string.",
            ),
        )
    try:
        parsed = _UREG.Unit(unit_str.strip())
    except Exception as exc:
        raise UnitConversionError(
            f"Unknown or invalid unit '{unit_str}': {exc}",
            issue=ValidationIssue(
                code="unit.parse_error",
                severity=Severity.ERROR,
                message=f"Unknown or invalid unit '{unit_str}'.",
                context={"unit": unit_str, "detail": str(exc)},
            ),
        ) from exc

    dim_vec = _pint_dim_to_vector(parsed.dimensionality)
    canonical = str(parsed)
    symbol = f"{parsed:~}"
    return UnitInfo(
        canonical_name=canonical,
        symbol=symbol,
        dimension=dim_vec,
        is_offset=_is_offset_unit(parsed),
    )


def are_units_compatible(unit_a: str, unit_b: str) -> bool:
    """Return True if two unit strings represent the same physical dimension."""
    info_a = parse_unit(unit_a)
    info_b = parse_unit(unit_b)
    return info_a.dimension == info_b.dimension


def convert_value(value: float, from_unit: str, to_unit: str) -> tuple[float, UnitInfo]:
    """Convert a finite scalar value from `from_unit` to `to_unit`."""
    if not math.isfinite(value):
        raise UnitConversionError(
            f"Cannot convert non-finite value {value!r}.",
            issue=ValidationIssue(
                code="unit.non_finite_value",
                severity=Severity.ERROR,
                message=f"Cannot convert non-finite value {value!r}.",
            ),
        )

    src_info = parse_unit(from_unit)
    dst_info = parse_unit(to_unit)

    if src_info.dimension != dst_info.dimension:
        raise UnitConversionError(
            f"Incompatible unit dimensions: '{from_unit}' ({src_info.dimension.format_si()}) "
            f"cannot be converted to '{to_unit}' ({dst_info.dimension.format_si()}).",
            issue=ValidationIssue(
                code="unit.incompatible_dimensions",
                severity=Severity.ERROR,
                message=(
                    f"Cannot convert '{from_unit}' ({src_info.dimension.format_si()}) "
                    f"to '{to_unit}' ({dst_info.dimension.format_si()})."
                ),
                context={"from_unit": from_unit, "to_unit": to_unit},
            ),
        )

    # Guard against mixing affine temperature (degC/degF) with delta units (delta_degC/delta_K)
    from_is_delta = "delta_" in src_info.canonical_name
    to_is_delta = "delta_" in dst_info.canonical_name
    if (src_info.is_offset and to_is_delta) or (from_is_delta and dst_info.is_offset):
        raise UnitConversionError(
            f"Cannot convert between affine temperature '{from_unit}' "
            f"and differential unit '{to_unit}'.",
            issue=ValidationIssue(
                code="unit.affine_differential_mismatch",
                severity=Severity.ERROR,
                message=(
                    f"Affine temperature '{from_unit}' and differential temperature '{to_unit}' "
                    "have incompatible semantics."
                ),
                context={"from_unit": from_unit, "to_unit": to_unit},
            ),
        )

    try:
        pint_q = _UREG.Quantity(value, src_info.canonical_name)
        converted = pint_q.to(dst_info.canonical_name)
        result = float(converted.magnitude)
    except Exception as exc:
        raise UnitConversionError(
            f"Failed to convert {value} '{from_unit}' to '{to_unit}': {exc}",
            issue=ValidationIssue(
                code="unit.conversion_failed",
                severity=Severity.ERROR,
                message=f"Conversion failed from '{from_unit}' to '{to_unit}'.",
                context={"from_unit": from_unit, "to_unit": to_unit, "detail": str(exc)},
            ),
        ) from exc

    return result, dst_info


def combine_units_mul(unit_a: str, unit_b: str) -> UnitInfo:
    """Return the combined UnitInfo for multiplying two multiplicative units."""
    info_a = parse_unit(unit_a)
    info_b = parse_unit(unit_b)
    if info_a.is_offset or info_b.is_offset:
        raise UnitConversionError(
            f"Cannot multiply offset/affine units '{unit_a}' and '{unit_b}'.",
            issue=ValidationIssue(
                code="unit.offset_arithmetic_forbidden",
                severity=Severity.ERROR,
                message="Multiplying affine/offset units is physically undefined.",
                context={"unit_a": unit_a, "unit_b": unit_b},
            ),
        )
    combined = _UREG.Unit(info_a.canonical_name) * _UREG.Unit(info_b.canonical_name)
    return parse_unit(str(combined))


def combine_units_div(unit_a: str, unit_b: str) -> UnitInfo:
    """Return the combined UnitInfo for dividing two multiplicative units."""
    info_a = parse_unit(unit_a)
    info_b = parse_unit(unit_b)
    if info_a.is_offset or info_b.is_offset:
        raise UnitConversionError(
            f"Cannot divide offset/affine units '{unit_a}' and '{unit_b}'.",
            issue=ValidationIssue(
                code="unit.offset_arithmetic_forbidden",
                severity=Severity.ERROR,
                message="Dividing affine/offset units is physically undefined.",
                context={"unit_a": unit_a, "unit_b": unit_b},
            ),
        )
    combined = _UREG.Unit(info_a.canonical_name) / _UREG.Unit(info_b.canonical_name)
    return parse_unit(str(combined))


def combine_units_pow(unit: str, exponent: int) -> UnitInfo:
    """Return the UnitInfo for raising a multiplicative unit to an integer power."""
    info = parse_unit(unit)
    if info.is_offset:
        raise UnitConversionError(
            f"Cannot exponentiate offset/affine unit '{unit}'.",
            issue=ValidationIssue(
                code="unit.offset_arithmetic_forbidden",
                severity=Severity.ERROR,
                message="Exponentiating an affine/offset unit is physically undefined.",
                context={"unit": unit, "exponent": exponent},
            ),
        )
    if exponent == 0:
        return parse_unit("dimensionless")
    combined = _UREG.Unit(info.canonical_name) ** exponent
    return parse_unit(str(combined))
