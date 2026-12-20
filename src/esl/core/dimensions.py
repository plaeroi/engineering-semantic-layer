"""SI base dimensional analysis with exact rational exponents."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

SI_BASE_SYMBOLS: tuple[str, ...] = ("M", "L", "T", "I", "Theta", "N", "J")


def _to_fraction(value: int | float | str | Fraction) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        return Fraction(value)
    return Fraction(value).limit_denominator(10_000)


@dataclass(frozen=True, slots=True)
class DimensionVector:
    """Immutable 7-dimensional SI exponent vector: M, L, T, I, Theta, N, J."""

    M: Fraction = Fraction(0)
    L: Fraction = Fraction(0)
    T: Fraction = Fraction(0)
    I: Fraction = Fraction(0)  # noqa: E741  SI base symbol for electric current
    Theta: Fraction = Fraction(0)
    N: Fraction = Fraction(0)
    J: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        for sym in SI_BASE_SYMBOLS:
            val = getattr(self, sym)
            if not isinstance(val, Fraction):
                object.__setattr__(self, sym, _to_fraction(val))

    @property
    def is_dimensionless(self) -> bool:
        """Return True if all seven SI base exponents are zero."""
        return all(getattr(self, sym) == 0 for sym in SI_BASE_SYMBOLS)

    def __mul__(self, other: DimensionVector) -> DimensionVector:
        if not isinstance(other, DimensionVector):
            return NotImplemented
        return DimensionVector(
            M=self.M + other.M,
            L=self.L + other.L,
            T=self.T + other.T,
            I=self.I + other.I,
            Theta=self.Theta + other.Theta,
            N=self.N + other.N,
            J=self.J + other.J,
        )

    def __truediv__(self, other: DimensionVector) -> DimensionVector:
        if not isinstance(other, DimensionVector):
            return NotImplemented
        return DimensionVector(
            M=self.M - other.M,
            L=self.L - other.L,
            T=self.T - other.T,
            I=self.I - other.I,
            Theta=self.Theta - other.Theta,
            N=self.N - other.N,
            J=self.J - other.J,
        )

    def __pow__(self, exponent: int | Fraction) -> DimensionVector:
        if not isinstance(exponent, (int, Fraction)):
            return NotImplemented
        exp = _to_fraction(exponent)
        return DimensionVector(
            M=self.M * exp,
            L=self.L * exp,
            T=self.T * exp,
            I=self.I * exp,
            Theta=self.Theta * exp,
            N=self.N * exp,
            J=self.J * exp,
        )

    def format_si(self) -> str:
        """Return a human-readable SI dimensional formula (e.g., 'M L^-1 T^-2')."""
        parts: list[str] = []
        for sym in SI_BASE_SYMBOLS:
            exp = getattr(self, sym)
            if exp == 0:
                continue
            if exp == 1:
                parts.append(sym)
            else:
                parts.append(f"{sym}^{exp}")
        return " ".join(parts) if parts else "dimensionless"

    def to_dict(self) -> dict[str, str]:
        """Serialize exponents as canonical rational strings."""
        return {sym: str(getattr(self, sym)) for sym in SI_BASE_SYMBOLS}

    @classmethod
    def from_mapping(cls, data: Mapping[str, int | float | str | Fraction]) -> DimensionVector:
        """Construct a DimensionVector from a mapping of SI base symbol to exponent."""
        kwargs = {sym: _to_fraction(data.get(sym, 0)) for sym in SI_BASE_SYMBOLS}
        return cls(**kwargs)


DIMENSIONLESS = DimensionVector()
LENGTH = DimensionVector(L=Fraction(1))
MASS = DimensionVector(M=Fraction(1))
TIME = DimensionVector(T=Fraction(1))
CURRENT = DimensionVector(I=Fraction(1))
TEMPERATURE = DimensionVector(Theta=Fraction(1))
AMOUNT = DimensionVector(N=Fraction(1))
LUMINOUS_INTENSITY = DimensionVector(J=Fraction(1))

VELOCITY = LENGTH / TIME
ACCELERATION = VELOCITY / TIME
FORCE = MASS * ACCELERATION
PRESSURE = FORCE / (LENGTH ** 2)
ENERGY = FORCE * LENGTH
POWER = ENERGY / TIME
TORQUE = FORCE * LENGTH
DENSITY = MASS / (LENGTH ** 3)
DYNAMIC_VISCOSITY = PRESSURE * TIME
