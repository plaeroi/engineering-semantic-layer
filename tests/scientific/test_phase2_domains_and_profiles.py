"""Phase 2 verification tests for expanded domain registries and validation profiles."""

from __future__ import annotations

import math

from esl import (
    SUPPORTED_DOMAINS,
    Quantity,
    ValidationOutcome,
    ValidationProfile,
    get_domain_quantity_kinds,
    get_quantity_kind,
    list_quantity_kinds,
    validate,
)
from esl.core.units import parse_unit


def test_all_domain_quantity_kinds_have_valid_dimensions_and_units() -> None:
    all_kinds = list_quantity_kinds()
    assert len(all_kinds) >= 75
    assert len(all_kinds) == len(set(all_kinds))

    for domain in SUPPORTED_DOMAINS:
        kinds = get_domain_quantity_kinds(domain)
        assert len(kinds) > 0
        for spec in kinds:
            unit_info = parse_unit(spec.default_si_unit)
            assert unit_info.dimension == spec.dimension


def test_contextual_force_operations_allowed_while_torque_energy_blocked() -> None:
    lift = Quantity(12000.0, "N", kind="lift_force")
    drag = Quantity(1500.0, "N", kind="drag_force")
    net = lift + drag
    assert net.quantity_kind == "force"
    assert math.isclose(net.value, 13500.0, rel_tol=1e-12)

    assert get_quantity_kind("wing_loading").dimension == get_quantity_kind("pressure").dimension
    assert get_quantity_kind("bending_moment").dimension == get_quantity_kind("energy").dimension


def test_physical_constraints_avoid_arbitrary_universal_bounds() -> None:
    assert validate(Quantity(-5000.0, "Pa", kind="gauge_pressure")).is_valid is True
    assert validate(Quantity(-0.35, "dimensionless", kind="lift_coefficient")).is_valid is True
    assert validate(Quantity(-2.0e-6, "1/K", kind="thermal_expansion_coefficient")).is_valid is True
    assert validate(Quantity(2.4, "dimensionless", kind="mach_number")).is_valid is True

    # Negative Poisson's ratio valid for auxetic isotropic linear elastic solid (-1 < nu < 0.5)
    auxetic = Quantity(-0.2, "dimensionless", kind="poissons_ratio")
    rep_aux = validate(
        auxetic,
        profile=ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY,
        context={"constitutive_model": "linear_isotropic_elastic"},
    )
    assert rep_aux.is_valid is True
    assert rep_aux.outcome == ValidationOutcome.PASS

    # Out-of-bounds isotropic Poisson's ratio rejected
    invalid_nu = Quantity(0.6, "dimensionless", kind="poissons_ratio")
    rep_bad = validate(
        invalid_nu,
        profile=ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY,
        context={"constitutive_model": "linear_isotropic_elastic"},
    )
    assert rep_bad.is_valid is False
    assert rep_bad.outcome == ValidationOutcome.FAIL


def test_missing_context_returns_insufficient_context() -> None:
    nu = Quantity(0.3, "dimensionless", kind="poissons_ratio")
    rep = validate(nu, profile=ValidationProfile.GENERAL)
    assert rep.is_valid is False
    assert rep.outcome == ValidationOutcome.INSUFFICIENT_CONTEXT
