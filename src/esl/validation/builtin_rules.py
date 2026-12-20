"""Built-in domain-scoped physical constraint rules and profile rules."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from esl.core.diagnostics import (
    DiagnosticCode,
    Severity,
    ValidationIssue,
    ValidationOutcome,
)
from esl.core.quantity import Quantity
from esl.validation.rules import (
    ValidationProfile,
    register_profile_rule,
    register_rule,
)


class AbsoluteTemperatureNonNegativeRule:
    """Equilibrium thermodynamic temperature must be >= 0 K."""

    rule_id = "thermo.absolute_temperature.non_negative"
    assumptions = (
        "Classical equilibrium thermodynamics on the Kelvin scale.",
        "Zero Kelvin represents the lower bound of absolute thermodynamic temperature.",
    )
    limitations = (
        "Does not apply to temperature differences (use kind='temperature_difference').",
        "Does not model specialized effective negative spin temperatures in quantum systems.",
    )

    def applies_to(self, quantity: Quantity) -> bool:
        return quantity.quantity_kind == "thermodynamic_temperature"

    def check(self, quantity: Quantity) -> ValidationIssue | None:
        kelvin_val = quantity.to("kelvin").value
        if kelvin_val < 0.0:
            return ValidationIssue(
                code=self.rule_id,
                severity=Severity.ERROR,
                message=(
                    f"Absolute thermodynamic temperature ({quantity.value} {quantity.unit}, "
                    f"equivalent to {kelvin_val} K) cannot be below 0 K."
                ),
                assumptions=self.assumptions,
                limitations=self.limitations,
                path="value",
                expected_condition="T >= 0 K",
                actual_condition=f"T = {kelvin_val} K",
                suggested_action="Verify temperature sensor/input or use temperature_difference.",
                context={"kelvin_value": kelvin_val},
            )
        return None


class AbsolutePressureNonNegativeRule:
    """Absolute pressure referenced to vacuum must be >= 0 Pa."""

    rule_id = "mechanics.absolute_pressure.non_negative"
    assumptions = ("Classical continuum mechanics with vacuum (0 Pa) as zero reference.",)
    limitations = (
        "Does not apply to gauge pressure (kind='gauge_pressure'), which may be negative.",
        "Does not model metastable liquids under tensile stress.",
    )

    def applies_to(self, quantity: Quantity) -> bool:
        return quantity.quantity_kind == "absolute_pressure"

    def check(self, quantity: Quantity) -> ValidationIssue | None:
        pa_val = quantity.to("pascal").value
        if pa_val < 0.0:
            return ValidationIssue(
                code=self.rule_id,
                severity=Severity.ERROR,
                message=f"Absolute pressure ({pa_val} Pa) cannot be below 0 Pa.",
                assumptions=self.assumptions,
                limitations=self.limitations,
                path="value",
                expected_condition="P_abs >= 0 Pa",
                actual_condition=f"P_abs = {pa_val} Pa",
                context={"pascal_value": pa_val},
            )
        return None


class MassNonNegativeRule:
    """Physical mass must be >= 0 kg."""

    rule_id = "mechanics.mass.non_negative"
    assumptions = ("Classical non-relativistic inertial/gravitational mass >= 0.",)
    limitations = ("Does not represent effective mass in condensed-matter band theory.",)

    def applies_to(self, quantity: Quantity) -> bool:
        return quantity.quantity_kind == "mass"

    def check(self, quantity: Quantity) -> ValidationIssue | None:
        kg_val = quantity.to("kilogram").value
        if kg_val < 0.0:
            return ValidationIssue(
                code=self.rule_id,
                severity=Severity.ERROR,
                message=f"Physical mass ({kg_val} kg) cannot be negative.",
                assumptions=self.assumptions,
                limitations=self.limitations,
                path="value",
                expected_condition="m >= 0 kg",
                actual_condition=f"m = {kg_val} kg",
                context={"kilogram_value": kg_val},
            )
        return None


class MachNumberNonNegativeRule:
    """Mach number (flow speed / speed of sound) must be >= 0."""

    rule_id = "aero.mach_number.non_negative"
    assumptions = ("Mach number defined as scalar speed ratio V / a with a > 0.",)
    limitations = (
        "Does not validate the thermodynamic speed-of-sound definition.",
        "Supersonic Mach numbers (M > 1) are valid and not capped at 1.",
    )

    def applies_to(self, quantity: Quantity) -> bool:
        return quantity.quantity_kind == "mach_number"

    def check(self, quantity: Quantity) -> ValidationIssue | None:
        if quantity.value < 0.0:
            return ValidationIssue(
                code=self.rule_id,
                severity=Severity.ERROR,
                message=f"Mach number ({quantity.value}) cannot be negative.",
                assumptions=self.assumptions,
                limitations=self.limitations,
                path="value",
                expected_condition="M >= 0",
                actual_condition=f"M = {quantity.value}",
            )
        return None


class ReynoldsNumberNonNegativeRule:
    """Reynolds number must be >= 0."""

    rule_id = "fluids.reynolds_number.non_negative"
    assumptions = ("Reynolds number Re = rho * V * L / mu with positive fluid properties.",)
    limitations = ("Does not verify characteristic length or viscosity constitutive model.",)

    def applies_to(self, quantity: Quantity) -> bool:
        return quantity.quantity_kind == "reynolds_number"

    def check(self, quantity: Quantity) -> ValidationIssue | None:
        if quantity.value < 0.0:
            return ValidationIssue(
                code=self.rule_id,
                severity=Severity.ERROR,
                message=f"Reynolds number ({quantity.value}) cannot be negative.",
                assumptions=self.assumptions,
                limitations=self.limitations,
                path="value",
                expected_condition="Re >= 0",
                actual_condition=f"Re = {quantity.value}",
            )
        return None


class NewtonianDynamicViscosityRule:
    """Dynamic viscosity must be strictly positive for conventional Newtonian fluids."""

    rule_id = "fluids.newtonian.dynamic_viscosity.positive"
    profiles = (ValidationProfile.FLUID_MECHANICS,)
    applicable_kinds = ("dynamic_viscosity",)
    required_context = ("fluid_model",)
    assumptions = ("Conventional Newtonian viscous fluid model (mu > 0).",)
    limitations = ("Inviscid Euler idealizations (mu = 0) and non-Newtonian apparent viscosities excluded.",)

    def evaluate(
        self,
        quantity: Quantity,
        *,
        profile: ValidationProfile,
        context: Mapping[str, Any],
    ) -> tuple[ValidationOutcome, ValidationIssue | None]:
        fluid_model = context.get("fluid_model", "newtonian")
        if fluid_model is None:
            return (
                ValidationOutcome.INSUFFICIENT_CONTEXT,
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message="Fluid constitutive model ('fluid_model') is required to validate dynamic_viscosity.",
                    assumptions=self.assumptions,
                    limitations=self.limitations,
                    suggested_action="Provide context={'fluid_model': 'newtonian'}.",
                ),
            )
        if fluid_model != "newtonian":
            return ValidationOutcome.NOT_APPLICABLE, None
        val_pa_s = quantity.to("pascal * second").value
        if val_pa_s <= 0.0:
            return (
                ValidationOutcome.FAIL,
                ValidationIssue(
                    code=self.rule_id,
                    severity=Severity.ERROR,
                    message=f"Newtonian dynamic viscosity ({val_pa_s} Pa*s) must be strictly positive.",
                    assumptions=self.assumptions,
                    limitations=self.limitations,
                    expected_condition="mu > 0 Pa*s",
                    actual_condition=f"mu = {val_pa_s} Pa*s",
                ),
            )
        return ValidationOutcome.PASS, None


class IsotropicElasticYoungsModulusRule:
    """Young's modulus must be strictly positive for stable linear isotropic elasticity."""

    rule_id = "materials.isotropic_elastic.youngs_modulus.positive"
    profiles = (ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY,)
    applicable_kinds = ("youngs_modulus",)
    required_context = ("constitutive_model",)
    assumptions = ("3D stable homogeneous isotropic linear elastic solid (E > 0).",)
    limitations = ("Does not apply to viscoelastic loss moduli or unstable metamaterials.",)

    def evaluate(
        self,
        quantity: Quantity,
        *,
        profile: ValidationProfile,
        context: Mapping[str, Any],
    ) -> tuple[ValidationOutcome, ValidationIssue | None]:
        model = context.get("constitutive_model", "linear_isotropic_elastic")
        if model != "linear_isotropic_elastic":
            return (
                ValidationOutcome.INSUFFICIENT_CONTEXT,
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message="Constitutive model must be 'linear_isotropic_elastic' for this rule.",
                    assumptions=self.assumptions,
                    limitations=self.limitations,
                ),
            )
        e_pa = quantity.to("pascal").value
        if e_pa <= 0.0:
            return (
                ValidationOutcome.FAIL,
                ValidationIssue(
                    code=self.rule_id,
                    severity=Severity.ERROR,
                    message=f"Young's modulus ({e_pa} Pa) must be strictly positive.",
                    assumptions=self.assumptions,
                    limitations=self.limitations,
                    expected_condition="E > 0 Pa",
                    actual_condition=f"E = {e_pa} Pa",
                ),
            )
        return ValidationOutcome.PASS, None


class IsotropicElasticPoissonsRatioRule:
    """Poisson's ratio must satisfy -1 < nu < 0.5 for 3D isotropic linear elastic stability."""

    rule_id = "materials.isotropic_elastic.poissons_ratio.stability"
    profiles = (ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY, ValidationProfile.GENERAL)
    applicable_kinds = ("poissons_ratio",)
    required_context = ("constitutive_model",)
    assumptions = (
        "3D homogeneous isotropic linear elastic solid with positive-definite strain energy.",
        "Permits negative Poisson's ratio (-1 < nu < 0) for isotropic auxetic solids.",
    )
    limitations = (
        "Anisotropic crystals/composites can exceed (-1, 0.5) bounds.",
        "Incompressible limit nu = 0.5 requires specialized mixed/penalty formulation.",
    )

    def evaluate(
        self,
        quantity: Quantity,
        *,
        profile: ValidationProfile,
        context: Mapping[str, Any],
    ) -> tuple[ValidationOutcome, ValidationIssue | None]:
        model = context.get("constitutive_model")
        if model is None and profile != ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY:
            return (
                ValidationOutcome.INSUFFICIENT_CONTEXT,
                ValidationIssue(
                    code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                    severity=Severity.WARNING,
                    message=(
                        "Poisson's ratio bounds depend on constitutive model; "
                        "provide context={'constitutive_model': 'linear_isotropic_elastic'} "
                        "or use ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY."
                    ),
                    assumptions=self.assumptions,
                    limitations=self.limitations,
                    suggested_action="Specify constitutive_model in validation context.",
                ),
            )
        active_model = model or "linear_isotropic_elastic"
        if active_model != "linear_isotropic_elastic":
            return ValidationOutcome.NOT_APPLICABLE, None
        nu = quantity.value
        if not (-1.0 < nu < 0.5):
            return (
                ValidationOutcome.FAIL,
                ValidationIssue(
                    code=self.rule_id,
                    severity=Severity.ERROR,
                    message=f"3D isotropic linear elastic Poisson's ratio ({nu}) must satisfy -1 < nu < 0.5.",
                    assumptions=self.assumptions,
                    limitations=self.limitations,
                    expected_condition="-1.0 < nu < 0.5",
                    actual_condition=f"nu = {nu}",
                ),
            )
        return ValidationOutcome.PASS, None


for _rule in (
    AbsoluteTemperatureNonNegativeRule(),
    AbsolutePressureNonNegativeRule(),
    MassNonNegativeRule(),
    MachNumberNonNegativeRule(),
    ReynoldsNumberNonNegativeRule(),
):
    register_rule(_rule)

for _prule in (
    NewtonianDynamicViscosityRule(),
    IsotropicElasticYoungsModulusRule(),
    IsotropicElasticPoissonsRatioRule(),
):
    register_profile_rule(_prule)
