"""Temperature differences must use the absolute operand's numerical scale."""

import pytest

from esl import Quantity


@pytest.mark.parametrize(
    ("value", "unit", "added", "subtracted"),
    [
        (1000, "mK", 2000, 0),
        (1.8, "degR", 3.6, 0),
        (1, "K", 2, 0),
        (20, "degC", 21, 19),
        (68, "degF", 69.8, 66.2),
    ],
)
def test_absolute_temperature_difference_uses_matching_scale(
    value: float, unit: str, added: float, subtracted: float
) -> None:
    absolute = Quantity(value, unit, kind="thermodynamic_temperature")
    difference = Quantity(1, "K", kind="temperature_difference")
    assert (absolute + difference).value == pytest.approx(added)
    assert (difference + absolute).value == pytest.approx(added)
    assert (absolute - difference).value == pytest.approx(subtracted)
    assert (absolute + difference).unit == absolute.unit
