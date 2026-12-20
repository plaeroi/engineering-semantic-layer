"""Parameterized verification matrix across all 79 registered ESL quantity kinds."""

from __future__ import annotations

import pytest

from esl import Quantity
from esl.core.diagnostics import (
    DimensionalMismatchError,
    QuantityKindMismatchError,
    UnitConversionError,
)
from esl.core.dimensions import LUMINOUS_INTENSITY
from esl.core.quantity_kinds import get_quantity_kind, list_quantity_kinds

ALL_QUANTITY_KINDS = list_quantity_kinds()


def test_quantity_kind_registry_count_is_79() -> None:
    assert len(ALL_QUANTITY_KINDS) == 79


@pytest.mark.parametrize("kind_name", ALL_QUANTITY_KINDS)
def test_every_registered_quantity_kind_constructs_and_rejects_incompatible_unit(
    kind_name: str,
) -> None:
    spec = get_quantity_kind(kind_name)
    q = Quantity(1.0, spec.default_si_unit, kind=spec.name)
    assert q.dimension == spec.dimension
    assert q.quantity_kind == spec.name

    bad_unit = "meter" if spec.dimension == LUMINOUS_INTENSITY else "candela"
    with pytest.raises(DimensionalMismatchError):
        Quantity(1.0, bad_unit, kind=spec.name)


def test_quantity_kind_semantic_and_affine_restrictions() -> None:
    # Torque vs Energy
    with pytest.raises(QuantityKindMismatchError):
        _ = Quantity(10.0, "N*m", kind="torque") + Quantity(10.0, "J", kind="energy")

    # Gauge vs Absolute pressure
    with pytest.raises(QuantityKindMismatchError):
        _ = Quantity(10.0, "kPa", kind="gauge_pressure") + Quantity(101.325, "kPa", kind="absolute_pressure")

    # Frequency vs Angular velocity (same T^-1 dimension)
    with pytest.raises(QuantityKindMismatchError):
        _ = Quantity(50.0, "Hz", kind="frequency") + Quantity(10.0, "rad/s", kind="angular_velocity")

    # Affine vs differential temperature restrictions
    with pytest.raises(UnitConversionError):
        Quantity(5.0, "degC", kind="temperature_difference")
    with pytest.raises(UnitConversionError):
        Quantity(5.0, "delta_degC", kind="thermodynamic_temperature")
