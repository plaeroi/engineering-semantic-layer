"""Property-based invariant tests using Hypothesis."""

from __future__ import annotations

import math

from hypothesis import given
from hypothesis import strategies as st

from esl import DimensionVector, Quantity

_MULTIPLICATIVE_UNIT_PAIRS = [
    ("m", "mm"),
    ("m", "ft"),
    ("Pa", "psi"),
    ("N", "lbf"),
    ("m/s", "knot"),
    ("kg", "slug"),
]


@given(
    value=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
    pair=st.sampled_from(_MULTIPLICATIVE_UNIT_PAIRS),
)
def test_conversion_roundtrip_invariant(value: float, pair: tuple[str, str]) -> None:
    u1, u2 = pair
    q = Quantity(value, u1)
    roundtrip = q.to(u2).to(u1)
    assert math.isclose(roundtrip.value, q.value, rel_tol=1e-11, abs_tol=1e-12)


@given(
    m1=st.integers(min_value=-3, max_value=3),
    l1=st.integers(min_value=-3, max_value=3),
    t1=st.integers(min_value=-3, max_value=3),
    m2=st.integers(min_value=-3, max_value=3),
    l2=st.integers(min_value=-3, max_value=3),
    t2=st.integers(min_value=-3, max_value=3),
)
def test_dimension_vector_algebra_invariants(
    m1: int, l1: int, t1: int, m2: int, l2: int, t2: int
) -> None:
    d1 = DimensionVector(M=m1, L=l1, T=t1)
    d2 = DimensionVector(M=m2, L=l2, T=t2)
    prod = d1 * d2
    assert (prod / d2) == d1
    assert (d1 * (d1 ** -1)).is_dimensionless


@given(
    value=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False),
    unit=st.sampled_from(["m", "ft", "Pa", "psi", "N*m", "J", "kelvin"]),
)
def test_identity_conversion_and_json_roundtrip_invariant(value: float, unit: str) -> None:
    q = Quantity(value, unit)
    same = q.to(q.unit)
    assert math.isclose(same.value, q.value, rel_tol=1e-12, abs_tol=0.0)
    restored = Quantity.from_json(q.to_json())
    assert restored == q
