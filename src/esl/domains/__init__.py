"""Domain registry views for Aerospace, Mechanical, Fluids, Thermodynamics, and EM."""

from __future__ import annotations

from esl.core.quantity_kinds import QuantityKind, get_quantity_kind, list_quantity_kinds

SUPPORTED_DOMAINS: tuple[str, ...] = (
    "general",
    "aerospace",
    "mechanical",
    "fluid_mechanics",
    "thermodynamics",
    "electromagnetics",
)


def get_domain_quantity_kinds(domain: str) -> tuple[QuantityKind, ...]:
    """Return all registered QuantityKind definitions belonging to `domain`."""
    return tuple(get_quantity_kind(name) for name in list_quantity_kinds(domain=domain))
