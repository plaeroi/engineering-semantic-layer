"""Unit tests for Pint-backed UnitEngine and edge-case rejections."""

from __future__ import annotations

import math

import pytest

from esl import UnitConversionError
from esl.core.units import are_units_compatible, convert_value, parse_unit


def test_unit_parsing_and_compatibility() -> None:
    mm = parse_unit("mm")
    meter = parse_unit("m")
    assert mm.dimension == meter.dimension
    assert are_units_compatible("psi", "Pa") is True
    assert are_units_compatible("Pa", "m/s") is False


@pytest.mark.parametrize("bad_unit", ["", "   ", "not_a_real_unit_xyz"])
def test_invalid_units_rejected(bad_unit: str) -> None:
    with pytest.raises(UnitConversionError):
        parse_unit(bad_unit)


@pytest.mark.parametrize("bad_value", [math.nan, math.inf, -math.inf])
def test_non_finite_conversion_rejected(bad_value: float) -> None:
    with pytest.raises(UnitConversionError):
        convert_value(bad_value, "m", "mm")


def test_aerospace_units_supported() -> None:
    val_mps, _ = convert_value(100.0, "knot", "m/s")
    assert math.isclose(val_mps, 100.0 * 1852.0 / 3600.0, rel_tol=1e-12)

    val_pa, _ = convert_value(1.0, "psi", "Pa")
    assert math.isclose(val_pa, 6894.757293168361, rel_tol=1e-12)
