"""Unit tests for SI DimensionVector algebra."""

from __future__ import annotations

from fractions import Fraction

from esl.core.dimensions import (
    ACCELERATION,
    DIMENSIONLESS,
    ENERGY,
    FORCE,
    LENGTH,
    MASS,
    POWER,
    PRESSURE,
    TIME,
    VELOCITY,
    DimensionVector,
)


def test_derived_dimensions_match_si_definitions() -> None:
    assert VELOCITY == LENGTH / TIME
    assert ACCELERATION == LENGTH / (TIME ** 2)
    assert FORCE == MASS * ACCELERATION
    assert PRESSURE == FORCE / (LENGTH ** 2)
    assert ENERGY == FORCE * LENGTH
    assert POWER == ENERGY / TIME


def test_rational_exponents_and_formatting() -> None:
    root_length = LENGTH ** Fraction(1, 2)
    assert root_length.L == Fraction(1, 2)
    assert (root_length ** 2) == LENGTH
    assert PRESSURE.format_si() == "M L^-1 T^-2"
    assert DIMENSIONLESS.format_si() == "dimensionless"
    assert DIMENSIONLESS.is_dimensionless is True


def test_dimension_dict_roundtrip() -> None:
    d = DimensionVector.from_mapping({"M": 1, "L": "1/2", "T": -2})
    reconstructed = DimensionVector.from_mapping(d.to_dict())
    assert reconstructed == d
