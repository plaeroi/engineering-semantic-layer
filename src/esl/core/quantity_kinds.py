"""Semantic quantity-kind registry and compatibility algebra."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from esl.core.diagnostics import QuantityKindMismatchError, Severity, ValidationIssue
from esl.core.dimensions import (
    ACCELERATION,
    AMOUNT,
    CURRENT,
    DENSITY,
    DIMENSIONLESS,
    DYNAMIC_VISCOSITY,
    ENERGY,
    FORCE,
    LENGTH,
    LUMINOUS_INTENSITY,
    MASS,
    POWER,
    PRESSURE,
    TEMPERATURE,
    TIME,
    TORQUE,
    VELOCITY,
    DimensionVector,
)

# Derived dimensions for Phase 2 domain registries
_AREA = LENGTH ** 2
_VOLUME = LENGTH ** 3
_FREQ = TIME ** -1
_KINEMATIC_VISCOSITY = _AREA / TIME
_VOLUMETRIC_FLOW = _VOLUME / TIME
_MASS_FLOW = MASS / TIME
_AREA_MOI = LENGTH ** 4
_MASS_MOI = MASS * _AREA
_STIFFNESS = FORCE / LENGTH
_PRESSURE_GRADIENT = PRESSURE / LENGTH
_SPECIFIC_ENERGY = ENERGY / MASS
_SPECIFIC_HEAT = _SPECIFIC_ENERGY / TEMPERATURE
_THERMAL_CONDUCTIVITY = POWER / (LENGTH * TEMPERATURE)
_HEAT_FLUX = POWER / _AREA
_ELECTRIC_CHARGE = CURRENT * TIME
_ELECTRIC_POTENTIAL = POWER / CURRENT
_ELECTRIC_FIELD = _ELECTRIC_POTENTIAL / LENGTH
_MAGNETIC_FLUX_DENSITY = FORCE / (CURRENT * LENGTH)
_MAGNETIC_FIELD_STRENGTH = CURRENT / LENGTH
_ELECTRICAL_CONDUCTIVITY = (CURRENT ** 2 * TIME ** 3) / (MASS * _VOLUME)
_ELECTRICAL_RESISTIVITY = DimensionVector.from_mapping({"M": 1, "L": 3, "T": -3, "I": -2})
_PERMITTIVITY = (CURRENT ** 2 * TIME ** 4) / (MASS * _VOLUME)
_PERMEABILITY = FORCE / (CURRENT ** 2)
_POWER_DENSITY = POWER / _VOLUME

# Unused base imports kept explicitly for registry extensibility
_ = (AMOUNT, LUMINOUS_INTENSITY)


@dataclass(frozen=True, slots=True)
class QuantityKind:
    """Definition of a distinct physical quantity kind."""

    name: str
    dimension: DimensionVector
    default_si_unit: str
    is_affine: bool = False
    description: str = ""
    domain: str = "general"
    display_name: str = ""
    semantic_restrictions: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    contextual_group: str | None = None

    def __post_init__(self) -> None:
        if not self.display_name:
            object.__setattr__(self, "display_name", self.name.replace("_", " ").title())


_BUILTIN_KINDS: tuple[QuantityKind, ...] = (
    # --- General ---
    QuantityKind("dimensionless", DIMENSIONLESS, "dimensionless", description="Pure dimensionless ratio"),
    QuantityKind(
        "plane_angle",
        DIMENSIONLESS,
        "radian",
        description="Planar angle",
        semantic_restrictions=("Not interchangeable with generic dimensionless ratios.",),
    ),
    QuantityKind("length", LENGTH, "meter", description="Spatial length or distance"),
    QuantityKind("area", _AREA, "meter ** 2", description="Surface area"),
    QuantityKind("volume", _VOLUME, "meter ** 3", description="Spatial volume"),
    QuantityKind("mass", MASS, "kilogram", description="Inertial or gravitational mass"),
    QuantityKind("time", TIME, "second", description="Time duration"),
    QuantityKind("velocity", VELOCITY, "meter / second", description="Linear velocity", contextual_group="velocity"),
    QuantityKind("acceleration", ACCELERATION, "meter / second ** 2", description="Linear acceleration"),
    QuantityKind("force", FORCE, "newton", description="Mechanical force", contextual_group="force"),
    QuantityKind("pressure", PRESSURE, "pascal", description="Mechanical pressure (unspecified reference)"),
    QuantityKind(
        "energy",
        ENERGY,
        "joule",
        description="Mechanical or thermal energy / work",
        semantic_restrictions=("Not interchangeable with torque or bending_moment.",),
    ),
    QuantityKind("power", POWER, "watt", description="Rate of energy transfer"),
    # --- Aerospace & Aerodynamics ---
    QuantityKind(
        "lift_force",
        FORCE,
        "newton",
        domain="aerospace",
        description="Aerodynamic force perpendicular to freestream velocity",
        contextual_group="force",
        assumptions=("Defined relative to wind/stability axis.",),
    ),
    QuantityKind(
        "drag_force",
        FORCE,
        "newton",
        domain="aerospace",
        description="Aerodynamic force parallel to freestream velocity",
        contextual_group="force",
        assumptions=("Defined relative to wind/stability axis.",),
    ),
    QuantityKind(
        "thrust",
        FORCE,
        "newton",
        domain="aerospace",
        description="Propulsive reaction force",
        contextual_group="force",
    ),
    QuantityKind(
        "wing_loading",
        PRESSURE,
        "newton / meter ** 2",
        domain="aerospace",
        description="Aircraft weight per unit reference wing area",
        semantic_restrictions=("Shares dimensions with pressure but represents force-per-area loading.",),
    ),
    QuantityKind(
        "dynamic_pressure",
        PRESSURE,
        "pascal",
        domain="aerospace",
        description="Kinetic energy per unit fluid volume (0.5 * rho * V^2)",
        assumptions=("Incompressible or local freestream dynamic pressure definition.",),
    ),
    QuantityKind(
        "mach_number",
        DIMENSIONLESS,
        "dimensionless",
        domain="aerospace",
        description="Ratio of flow speed to local speed of sound",
    ),
    QuantityKind(
        "reynolds_number",
        DIMENSIONLESS,
        "dimensionless",
        domain="aerospace",
        description="Ratio of inertial to viscous forces",
    ),
    QuantityKind(
        "lift_coefficient",
        DIMENSIONLESS,
        "dimensionless",
        domain="aerospace",
        description="Non-dimensional lift force normalized by dynamic pressure and reference area",
    ),
    QuantityKind(
        "drag_coefficient",
        DIMENSIONLESS,
        "dimensionless",
        domain="aerospace",
        description="Non-dimensional drag force normalized by dynamic pressure and reference area",
    ),
    QuantityKind(
        "moment_coefficient",
        DIMENSIONLESS,
        "dimensionless",
        domain="aerospace",
        description="Non-dimensional aerodynamic moment normalized by dynamic pressure, area, and reference length",
    ),
    QuantityKind(
        "angle_of_attack",
        DIMENSIONLESS,
        "radian",
        domain="aerospace",
        description="Angle between body reference line and incoming flow vector",
        contextual_group="plane_angle",
    ),
    QuantityKind(
        "sideslip_angle",
        DIMENSIONLESS,
        "radian",
        domain="aerospace",
        description="Angle between aircraft plane of symmetry and incoming flow vector",
        contextual_group="plane_angle",
    ),
    QuantityKind(
        "aspect_ratio",
        DIMENSIONLESS,
        "dimensionless",
        domain="aerospace",
        description="Ratio of wing span squared to reference wing area",
    ),
    QuantityKind(
        "specific_impulse",
        TIME,
        "second",
        domain="aerospace",
        description="Thrust per unit propellant weight flow rate",
        assumptions=("Standard Earth gravity g0 = 9.80665 m/s^2 assumed for time-unit Isp.",),
    ),
    QuantityKind(
        "flight_velocity",
        VELOCITY,
        "meter / second",
        domain="aerospace",
        description="Vehicle airspeed or flight-path speed",
        contextual_group="velocity",
    ),
    QuantityKind(
        "angular_velocity",
        _FREQ,
        "radian / second",
        domain="aerospace",
        description="Rate of change of angular orientation",
    ),
    # --- Mechanical & Structural ---
    QuantityKind(
        "normal_stress",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Stress component normal to a cross-sectional plane",
        contextual_group="stress",
    ),
    QuantityKind(
        "shear_stress",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Stress component tangential to a cross-sectional plane",
        contextual_group="stress",
    ),
    QuantityKind(
        "normal_strain",
        DIMENSIONLESS,
        "dimensionless",
        domain="mechanical",
        description="Relative axial deformation (Delta L / L)",
    ),
    QuantityKind(
        "shear_strain",
        DIMENSIONLESS,
        "dimensionless",
        domain="mechanical",
        description="Angular distortion strain",
    ),
    QuantityKind(
        "youngs_modulus",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Tensile/compressive elastic modulus",
    ),
    QuantityKind(
        "shear_modulus",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Modulus of rigidity under shear",
    ),
    QuantityKind(
        "bulk_modulus",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Resistance to uniform hydrostatic compression",
    ),
    QuantityKind(
        "poissons_ratio",
        DIMENSIONLESS,
        "dimensionless",
        domain="mechanical",
        description="Negative ratio of transverse strain to axial strain",
    ),
    QuantityKind(
        "yield_strength",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Stress at which material begins plastic deformation",
    ),
    QuantityKind(
        "ultimate_tensile_strength",
        PRESSURE,
        "pascal",
        domain="mechanical",
        description="Maximum engineering stress sustained under tension",
    ),
    QuantityKind(
        "density",
        DENSITY,
        "kilogram / meter ** 3",
        domain="mechanical",
        description="Mass per unit volume (solid or fluid)",
    ),
    QuantityKind(
        "mass_moment_of_inertia",
        _MASS_MOI,
        "kilogram * meter ** 2",
        domain="mechanical",
        description="Rotational inertia about a declared axis",
    ),
    QuantityKind(
        "area_moment_of_inertia",
        _AREA_MOI,
        "meter ** 4",
        domain="mechanical",
        description="Second moment of cross-sectional area",
    ),
    QuantityKind(
        "bending_moment",
        TORQUE,
        "newton * meter",
        domain="mechanical",
        description="Internal structural bending moment",
        semantic_restrictions=("Not interchangeable with energy.",),
    ),
    QuantityKind(
        "torque",
        TORQUE,
        "newton * meter",
        domain="mechanical",
        description="Moment of force (axial vector magnitude)",
        semantic_restrictions=("Not interchangeable with energy.",),
    ),
    QuantityKind(
        "stiffness",
        _STIFFNESS,
        "newton / meter",
        domain="mechanical",
        description="Force per unit deflection",
    ),
    # --- Fluid Mechanics ---
    QuantityKind(
        "static_pressure",
        PRESSURE,
        "pascal",
        domain="fluid_mechanics",
        description="Thermodynamic pressure of a fluid at rest relative to the flow",
    ),
    QuantityKind(
        "total_pressure",
        PRESSURE,
        "pascal",
        domain="fluid_mechanics",
        description="Stagnation pressure when flow is brought isentropically to rest",
    ),
    QuantityKind(
        "absolute_pressure",
        PRESSURE,
        "pascal",
        domain="fluid_mechanics",
        description="Pressure referenced to vacuum",
        semantic_restrictions=("Cannot combine with gauge_pressure without reference ambient pressure.",),
    ),
    QuantityKind(
        "gauge_pressure",
        PRESSURE,
        "pascal",
        domain="fluid_mechanics",
        description="Pressure referenced to local ambient atmospheric pressure",
        semantic_restrictions=("Cannot combine with absolute_pressure without reference ambient pressure.",),
    ),
    QuantityKind(
        "dynamic_viscosity",
        DYNAMIC_VISCOSITY,
        "pascal * second",
        domain="fluid_mechanics",
        description="Dynamic fluid viscosity (shear stress per unit velocity gradient)",
    ),
    QuantityKind(
        "kinematic_viscosity",
        _KINEMATIC_VISCOSITY,
        "meter ** 2 / second",
        domain="fluid_mechanics",
        description="Ratio of dynamic viscosity to fluid density",
    ),
    QuantityKind(
        "volumetric_flow_rate",
        _VOLUMETRIC_FLOW,
        "meter ** 3 / second",
        domain="fluid_mechanics",
        description="Volume of fluid passing a cross-section per unit time",
    ),
    QuantityKind(
        "mass_flow_rate",
        _MASS_FLOW,
        "kilogram / second",
        domain="fluid_mechanics",
        description="Mass of fluid passing a cross-section per unit time",
    ),
    QuantityKind(
        "vorticity",
        _FREQ,
        "1 / second",
        domain="fluid_mechanics",
        description="Curl of the fluid velocity field",
    ),
    QuantityKind(
        "circulation",
        _KINEMATIC_VISCOSITY,
        "meter ** 2 / second",
        domain="fluid_mechanics",
        description="Line integral of fluid velocity around a closed contour",
    ),
    QuantityKind(
        "pressure_gradient",
        _PRESSURE_GRADIENT,
        "pascal / meter",
        domain="fluid_mechanics",
        description="Spatial rate of change of pressure",
    ),
    QuantityKind(
        "speed_of_sound",
        VELOCITY,
        "meter / second",
        domain="fluid_mechanics",
        description="Acoustic wave propagation speed in a medium",
        contextual_group="velocity",
    ),
    # --- Thermodynamics & Heat Transfer ---
    QuantityKind(
        "thermodynamic_temperature",
        TEMPERATURE,
        "kelvin",
        is_affine=True,
        domain="thermodynamics",
        description="Absolute thermodynamic temperature",
    ),
    QuantityKind(
        "temperature_difference",
        TEMPERATURE,
        "kelvin",
        is_affine=False,
        domain="thermodynamics",
        description="Differential temperature interval",
    ),
    QuantityKind(
        "specific_heat_capacity",
        _SPECIFIC_HEAT,
        "joule / (kilogram * kelvin)",
        domain="thermodynamics",
        description="Heat energy per unit mass per unit temperature change",
    ),
    QuantityKind(
        "thermal_conductivity",
        _THERMAL_CONDUCTIVITY,
        "watt / (meter * kelvin)",
        domain="thermodynamics",
        description="Fourier heat conduction proportionality coefficient",
    ),
    QuantityKind(
        "thermal_diffusivity",
        _KINEMATIC_VISCOSITY,
        "meter ** 2 / second",
        domain="thermodynamics",
        description="Ratio of thermal conductivity to volumetric heat capacity",
    ),
    QuantityKind(
        "heat_flux",
        _HEAT_FLUX,
        "watt / meter ** 2",
        domain="thermodynamics",
        description="Thermal power per unit surface area",
    ),
    QuantityKind(
        "specific_enthalpy",
        _SPECIFIC_ENERGY,
        "joule / kilogram",
        domain="thermodynamics",
        description="Enthalpy per unit mass",
    ),
    QuantityKind(
        "specific_internal_energy",
        _SPECIFIC_ENERGY,
        "joule / kilogram",
        domain="thermodynamics",
        description="Internal energy per unit mass",
    ),
    QuantityKind(
        "specific_entropy",
        _SPECIFIC_HEAT,
        "joule / (kilogram * kelvin)",
        domain="thermodynamics",
        description="Entropy per unit mass",
    ),
    QuantityKind(
        "thermal_expansion_coefficient",
        TEMPERATURE ** -1,
        "1 / kelvin",
        domain="thermodynamics",
        description="Fractional dimensional change per unit temperature change",
    ),
    # --- Electrical & Electromagnetics ---
    QuantityKind(
        "electric_potential",
        _ELECTRIC_POTENTIAL,
        "volt",
        domain="electromagnetics",
        description="Electrostatic potential or voltage",
    ),
    QuantityKind(
        "electric_field_strength",
        _ELECTRIC_FIELD,
        "volt / meter",
        domain="electromagnetics",
        description="Force per unit charge",
    ),
    QuantityKind(
        "magnetic_flux_density",
        _MAGNETIC_FLUX_DENSITY,
        "tesla",
        domain="electromagnetics",
        description="Magnetic B-field",
    ),
    QuantityKind(
        "magnetic_field_strength",
        _MAGNETIC_FIELD_STRENGTH,
        "ampere / meter",
        domain="electromagnetics",
        description="Magnetizing H-field",
    ),
    QuantityKind(
        "electrical_conductivity",
        _ELECTRICAL_CONDUCTIVITY,
        "siemens / meter",
        domain="electromagnetics",
        description="Material ability to conduct electric current",
    ),
    QuantityKind(
        "electrical_resistivity",
        _ELECTRICAL_RESISTIVITY,
        "ohm * meter",
        domain="electromagnetics",
        description="Material resistance to electric current",
    ),
    QuantityKind(
        "permittivity",
        _PERMITTIVITY,
        "farad / meter",
        domain="electromagnetics",
        description="Electric polarizability of a dielectric medium",
    ),
    QuantityKind(
        "permeability",
        _PERMEABILITY,
        "henry / meter",
        domain="electromagnetics",
        description="Magnetic permeability of a medium",
    ),
    QuantityKind(
        "electric_charge",
        _ELECTRIC_CHARGE,
        "coulomb",
        domain="electromagnetics",
        description="Electric charge",
    ),
    QuantityKind(
        "frequency",
        _FREQ,
        "hertz",
        domain="electromagnetics",
        description="Periodic frequency",
    ),
    QuantityKind(
        "power_density",
        _POWER_DENSITY,
        "watt / meter ** 3",
        domain="electromagnetics",
        description="Power per unit volume",
    ),
    QuantityKind("electric_current", CURRENT, "ampere", domain="electromagnetics", description="Electric current"),
)

_REGISTRY: dict[str, QuantityKind] = {spec.name: spec for spec in _BUILTIN_KINDS}

_MULTIPLICATIVE_KIND_RULES: dict[tuple[str, Literal["mul", "div"], str], str] = {
    ("length", "mul", "length"): "area",
    ("area", "mul", "length"): "volume",
    ("length", "mul", "area"): "volume",
    ("length", "div", "time"): "velocity",
    ("velocity", "div", "time"): "acceleration",
    ("mass", "mul", "acceleration"): "force",
    ("acceleration", "mul", "mass"): "force",
    ("force", "div", "area"): "pressure",
    ("energy", "div", "time"): "power",
    ("power", "mul", "time"): "energy",
    ("mass", "div", "volume"): "density",
    ("density", "mul", "volume"): "mass",
    ("mass", "div", "time"): "mass_flow_rate",
    ("volume", "div", "time"): "volumetric_flow_rate",
    ("density", "mul", "volumetric_flow_rate"): "mass_flow_rate",
    ("volumetric_flow_rate", "mul", "density"): "mass_flow_rate",
}

_POWER_KIND_RULES: dict[tuple[str, int], str] = {
    ("length", 2): "area",
    ("length", 3): "volume",
}


def get_quantity_kind(name: str) -> QuantityKind:
    """Look up a registered QuantityKind by canonical name."""
    spec = _REGISTRY.get(name)
    if spec is None:
        raise QuantityKindMismatchError(
            f"Unknown quantity kind '{name}'.",
            issue=ValidationIssue(
                code="quantity_kind.unknown",
                severity=Severity.ERROR,
                message=f"Unknown quantity kind '{name}'.",
                context={"quantity_kind": name},
            ),
        )
    return spec


def register_quantity_kind(spec: QuantityKind) -> None:
    """Register a custom QuantityKind (raises if name already exists with different definition)."""
    existing = _REGISTRY.get(spec.name)
    if existing is not None and existing != spec:
        raise QuantityKindMismatchError(
            f"Quantity kind '{spec.name}' is already registered with a different definition.",
            issue=ValidationIssue(
                code="quantity_kind.duplicate",
                severity=Severity.ERROR,
                message=f"Quantity kind '{spec.name}' is already registered.",
                context={"quantity_kind": spec.name},
            ),
        )
    _REGISTRY[spec.name] = spec


def list_quantity_kinds(*, domain: str | None = None) -> tuple[str, ...]:
    """Return registered quantity-kind names in sorted order, optionally filtered by domain."""
    if domain is None:
        return tuple(sorted(_REGISTRY))
    return tuple(sorted(name for name, spec in _REGISTRY.items() if spec.domain == domain))


def check_additive_kind_compatibility(kind_a: str | None, kind_b: str | None) -> str | None:
    """Validate that two quantity kinds can be added, subtracted, or compared."""
    if kind_a is None and kind_b is None:
        return None
    if kind_a == kind_b:
        return kind_a
    if kind_a is not None and kind_b is not None:
        spec_a = get_quantity_kind(kind_a)
        spec_b = get_quantity_kind(kind_b)
        if (
            spec_a.contextual_group is not None
            and spec_a.contextual_group == spec_b.contextual_group
        ):
            return spec_a.contextual_group
    raise QuantityKindMismatchError(
        f"Incompatible quantity kinds: '{kind_a}' and '{kind_b}' cannot be combined directly.",
        issue=ValidationIssue(
            code="quantity_kind.incompatible",
            severity=Severity.ERROR,
            message=f"Quantity kinds '{kind_a}' and '{kind_b}' are semantically incompatible.",
            context={"kind_a": kind_a, "kind_b": kind_b},
        ),
    )


def infer_multiplicative_kind(
    kind_a: str | None,
    op: Literal["mul", "div"],
    kind_b: str | None,
) -> str | None:
    """Infer an unambiguous derived quantity kind, or return None when ambiguous."""
    if kind_a is None or kind_b is None:
        return None
    return _MULTIPLICATIVE_KIND_RULES.get((kind_a, op, kind_b))


def infer_power_kind(kind: str | None, exponent: int) -> str | None:
    """Infer an unambiguous quantity kind for integer exponentiation."""
    if kind is None:
        return None
    if exponent == 1:
        return kind
    if exponent == 0:
        return "dimensionless"
    return _POWER_KIND_RULES.get((kind, exponent))
