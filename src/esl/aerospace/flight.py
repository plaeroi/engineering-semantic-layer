"""Standard Atmosphere (ISA 1976 / ISO 2533) and unit-checked aerospace flight relations."""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict

from esl.core.diagnostics import DimensionalMismatchError
from esl.core.dimensions import FORCE, LENGTH, MASS, PRESSURE, TIME, TORQUE, VELOCITY
from esl.core.quantity import Quantity
from esl.provenance.records import ProvenanceEntry, SourceKind

_AREA = LENGTH ** 2

_G0 = 9.80665  # m/s^2 (exact BIPM standard gravity)
_R_AIR = 287.05287  # J/(kg*K) specific gas constant for dry air
_GAMMA_AIR = 1.4
_T0 = 288.15  # K
_P0 = 101325.0  # Pa
_SUTHERLAND_C1 = 1.458e-6  # kg/(m*s*K^0.5)
_SUTHERLAND_S = 110.4  # K


class ISAAtmosphereState(BaseModel):
    """Immutable International Standard Atmosphere state at geometric/geopotential altitude."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    altitude_m: float
    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    speed_of_sound_m_s: float
    dynamic_viscosity_pa_s: float
    kinematic_viscosity_m2_s: float
    layer_name: str
    assumptions: tuple[str, ...] = (
        "ISO 2533 / U.S. Standard Atmosphere 1976 dry-air ideal-gas model (gamma=1.4, R=287.05287 J/(kg*K)).",
        "Sutherland dynamic viscosity law (C1=1.458e-6 kg/(m*s*K^0.5), S=110.4 K).",
    )
    limitations: tuple[str, ...] = (
        "Valid for geopotential altitudes in [0, 32000] m; neglects humidity and non-standard day offsets.",
    )


class AerodynamicCoefficientsResult(BaseModel):
    """Immutable dimensionless aerodynamic coefficients."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    lift_coefficient: float | None = None
    drag_coefficient: float | None = None
    moment_coefficient: float | None = None
    lift_to_drag: float | None = None
    assumptions: tuple[str, ...] = (
        "Normalized by dynamic pressure q_inf * reference_area (and reference_chord for C_M).",
    )


def isa_atmosphere(altitude: Quantity) -> ISAAtmosphereState:
    """Compute ISA 1976 atmospheric properties for altitude in [0, 32000] m."""
    if altitude.dimension != LENGTH:
        raise DimensionalMismatchError(
            f"Altitude must have length dimension (L), got {altitude.dimension.format_si()}."
        )
    h = altitude.to("m").value
    if h < 0.0 or h > 32_000.0:
        raise ValueError(f"ISA model supports altitude in [0, 32000] m, got {h} m.")

    if h <= 11_000.0:
        layer = "Troposphere"
        lapse = -0.0065
        temp = _T0 + lapse * h
        pres = _P0 * (temp / _T0) ** (-_G0 / (lapse * _R_AIR))
    elif h <= 20_000.0:
        layer = "Tropopause / Lower Stratosphere"
        t11 = _T0 - 0.0065 * 11_000.0
        p11 = _P0 * (t11 / _T0) ** (-_G0 / (-0.0065 * _R_AIR))
        temp = t11
        pres = p11 * math.exp(-_G0 * (h - 11_000.0) / (_R_AIR * temp))
    else:
        layer = "Upper Stratosphere"
        t11 = _T0 - 0.0065 * 11_000.0
        p11 = _P0 * (t11 / _T0) ** (-_G0 / (-0.0065 * _R_AIR))
        p20 = p11 * math.exp(-_G0 * 9_000.0 / (_R_AIR * t11))
        lapse = 0.001
        temp = t11 + lapse * (h - 20_000.0)
        pres = p20 * (temp / t11) ** (-_G0 / (lapse * _R_AIR))

    rho = pres / (_R_AIR * temp)
    a = math.sqrt(_GAMMA_AIR * _R_AIR * temp)
    mu = _SUTHERLAND_C1 * (temp ** 1.5) / (temp + _SUTHERLAND_S)
    nu = mu / rho
    return ISAAtmosphereState(
        altitude_m=h,
        temperature_k=temp,
        pressure_pa=pres,
        density_kg_m3=rho,
        speed_of_sound_m_s=a,
        dynamic_viscosity_pa_s=mu,
        kinematic_viscosity_m2_s=nu,
        layer_name=layer,
    )


def mach_number(velocity: Quantity, speed_of_sound: Quantity) -> Quantity:
    """Compute Mach number M = |V| / a."""
    if velocity.dimension != VELOCITY or speed_of_sound.dimension != VELOCITY:
        raise DimensionalMismatchError("mach_number requires velocity dimensions (L T^-1).")
    v = velocity.to("m/s").value
    a = speed_of_sound.to("m/s").value
    if a <= 0.0:
        raise ValueError("Speed of sound must be strictly positive.")
    val = abs(v) / a
    return Quantity(
        val,
        "dimensionless",
        kind="mach_number",
        provenance=velocity.provenance.append(
            ProvenanceEntry(operation="mach_number", to_unit="dimensionless", to_value=val),
            source_kind=SourceKind.DERIVED,
        ),
    )


def dynamic_pressure(density: Quantity, velocity: Quantity) -> Quantity:
    """Compute incompressible dynamic pressure q = 0.5 * rho * V^2."""
    if density.dimension != (MASS / (LENGTH ** 3)) or velocity.dimension != VELOCITY:
        raise DimensionalMismatchError("dynamic_pressure requires density (M L^-3) and velocity (L T^-1).")
    rho = density.to("kg/m^3").value
    v = velocity.to("m/s").value
    if rho < 0.0:
        raise ValueError("Fluid density must be non-negative.")
    q_val = 0.5 * rho * v * v
    return Quantity(
        q_val,
        "Pa",
        kind="dynamic_pressure",
        provenance=density.provenance.append(
            ProvenanceEntry(operation="dynamic_pressure", to_unit="Pa", to_value=q_val),
            source_kind=SourceKind.DERIVED,
        ),
    )


def reynolds_number(
    density: Quantity,
    velocity: Quantity,
    characteristic_length: Quantity,
    dynamic_viscosity: Quantity,
) -> Quantity:
    """Compute Reynolds number Re = rho * |V| * L / mu."""
    if (
        density.dimension != (MASS / (LENGTH ** 3))
        or velocity.dimension != VELOCITY
        or characteristic_length.dimension != LENGTH
        or dynamic_viscosity.dimension != (PRESSURE * TIME)
    ):
        raise DimensionalMismatchError("Invalid physical dimensions for Reynolds number.")
    rho = density.to("kg/m^3").value
    v = abs(velocity.to("m/s").value)
    length = characteristic_length.to("m").value
    mu = dynamic_viscosity.to("Pa*s").value
    if rho < 0.0 or length < 0.0 or mu <= 0.0:
        raise ValueError("Reynolds number requires rho >= 0, length >= 0, and mu > 0.")
    re_val = rho * v * length / mu
    return Quantity(
        re_val,
        "dimensionless",
        kind="reynolds_number",
        provenance=density.provenance.append(
            ProvenanceEntry(operation="reynolds_number", to_unit="dimensionless", to_value=re_val),
            source_kind=SourceKind.DERIVED,
        ),
    )


def aerodynamic_coefficients(
    *,
    q_inf: Quantity,
    ref_area: Quantity,
    lift: Quantity | None = None,
    drag: Quantity | None = None,
    moment: Quantity | None = None,
    ref_chord: Quantity | None = None,
) -> AerodynamicCoefficientsResult:
    """Compute dimensionless CL, CD, CM, and L/D from forces/moments and reference conditions."""
    if q_inf.dimension != PRESSURE or ref_area.dimension != _AREA:
        raise DimensionalMismatchError("q_inf must be pressure and ref_area must be area.")
    q_pa = q_inf.to("Pa").value
    s_m2 = ref_area.to("m^2").value
    if q_pa <= 0.0 or s_m2 <= 0.0:
        raise ValueError("q_inf and ref_area must be strictly positive.")
    denom = q_pa * s_m2

    cl: float | None = None
    cd: float | None = None
    cm: float | None = None
    if lift is not None:
        if lift.dimension != FORCE:
            raise DimensionalMismatchError("lift must have force dimension.")
        cl = lift.to("N").value / denom
    if drag is not None:
        if drag.dimension != FORCE:
            raise DimensionalMismatchError("drag must have force dimension.")
        cd = drag.to("N").value / denom
    if moment is not None:
        if moment.dimension != TORQUE:
            raise DimensionalMismatchError("moment must have torque/moment dimension.")
        if ref_chord is None or ref_chord.dimension != LENGTH:
            raise DimensionalMismatchError("ref_chord (length) is required for moment_coefficient.")
        c_m = ref_chord.to("m").value
        if c_m <= 0.0:
            raise ValueError("ref_chord must be strictly positive.")
        cm = moment.to("N*m").value / (denom * c_m)
    l_over_d = (cl / cd) if (cl is not None and cd is not None and cd != 0.0) else None
    return AerodynamicCoefficientsResult(
        lift_coefficient=cl,
        drag_coefficient=cd,
        moment_coefficient=cm,
        lift_to_drag=l_over_d,
    )
