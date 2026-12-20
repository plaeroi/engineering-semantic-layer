"""Structured material property contracts and constitutive consistency validation."""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from esl.core.diagnostics import (
    DiagnosticCode,
    Severity,
    ValidationIssue,
    ValidationOutcome,
    ValidationReport,
)
from esl.core.quantity import Quantity
from esl.schema.contracts import EngineeringQuantitySchema
from esl.version import ESL_PHASE2_SCHEMA_VERSION


class MaterialModel(StrEnum):
    """Declared constitutive model governing material property interpretation."""

    LINEAR_ISOTROPIC_ELASTIC = "linear_isotropic_elastic"
    ORTHOTROPIC_ELASTIC = "orthotropic_elastic"
    ANISOTROPIC = "anisotropic"
    NONLINEAR_ELASTIC = "nonlinear_elastic"
    FLUID_NEWTONIAN = "fluid_newtonian"
    UNSPECIFIED = "unspecified"


class MaterialCondition(BaseModel):
    """Reference environmental/mechanical state for a material property."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    temperature: EngineeringQuantitySchema | None = None
    pressure: EngineeringQuantitySchema | None = None
    orientation: str | None = None
    notes: str | None = None


class MaterialProperty(BaseModel):
    """Single material property backed by an ESL EngineeringQuantity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    property_id: str
    quantity: EngineeringQuantitySchema
    constitutive_model: MaterialModel = MaterialModel.UNSPECIFIED
    condition: MaterialCondition | None = None
    source_reference: str | None = None

    @classmethod
    def from_quantity(
        cls,
        *,
        property_id: str,
        quantity: Quantity,
        constitutive_model: MaterialModel = MaterialModel.UNSPECIFIED,
        condition: MaterialCondition | None = None,
        source_reference: str | None = None,
    ) -> MaterialProperty:
        """Create a MaterialProperty from a live `Quantity` instance."""
        return cls(
            property_id=property_id,
            quantity=EngineeringQuantitySchema.from_quantity(quantity),
            constitutive_model=constitutive_model,
            condition=condition,
            source_reference=source_reference,
        )


class Material(BaseModel):
    """Material identity and constitutive model metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    material_id: str
    name: str
    constitutive_model: MaterialModel = MaterialModel.UNSPECIFIED
    description: str = ""


class MaterialPropertySet(BaseModel):
    """Collection of properties for a material with constitutive consistency validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["0.2.0"] = ESL_PHASE2_SCHEMA_VERSION
    material: Material
    properties: dict[str, MaterialProperty] = Field(default_factory=dict)

    def validate_consistency(
        self,
        *,
        rel_tol: float = 1e-4,
        abs_tol: float = 0.0,
    ) -> ValidationReport:
        """Validate cross-property mathematical consistency under the declared constitutive model."""
        if self.material.constitutive_model == MaterialModel.UNSPECIFIED:
            return ValidationReport(
                is_valid=False,
                outcome=ValidationOutcome.INSUFFICIENT_CONTEXT,
                profile="materials",
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                        severity=Severity.WARNING,
                        message="Material constitutive_model is unspecified; cannot verify cross-property relations.",
                        suggested_action="Declare a constitutive_model on Material.",
                    ),
                ),
            )

        if self.material.constitutive_model != MaterialModel.LINEAR_ISOTROPIC_ELASTIC:
            return ValidationReport(
                is_valid=True,
                outcome=ValidationOutcome.NOT_APPLICABLE,
                profile=self.material.constitutive_model.value,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.MATERIAL_MODEL_INCOMPATIBLE.value,
                        severity=Severity.INFO,
                        message=(
                            f"Isotropic linear elastic relations (G, K from E, nu) do not apply "
                            f"to constitutive_model={self.material.constitutive_model.value!r}."
                        ),
                    ),
                ),
            )

        issues: list[ValidationIssue] = []
        e_prop = self.properties.get("youngs_modulus")
        nu_prop = self.properties.get("poissons_ratio")
        g_prop = self.properties.get("shear_modulus")
        k_prop = self.properties.get("bulk_modulus")

        if e_prop is None or nu_prop is None:
            return ValidationReport(
                is_valid=False,
                outcome=ValidationOutcome.INSUFFICIENT_CONTEXT,
                profile=MaterialModel.LINEAR_ISOTROPIC_ELASTIC.value,
                issues=(
                    ValidationIssue(
                        code=DiagnosticCode.MISSING_PHYSICAL_CONTEXT.value,
                        severity=Severity.WARNING,
                        message="Both 'youngs_modulus' and 'poissons_ratio' are required for isotropic consistency.",
                    ),
                ),
            )

        e_pa = e_prop.quantity.to_quantity().to("pascal").value
        nu_val = nu_prop.quantity.to_quantity().value

        if e_pa <= 0.0:
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MATERIAL_PROPERTY_INCONSISTENT.value,
                    severity=Severity.ERROR,
                    message=f"Young's modulus E ({e_pa} Pa) must be > 0 for stable isotropic elasticity.",
                    path="properties.youngs_modulus",
                )
            )
        if not (-1.0 < nu_val < 0.5):
            issues.append(
                ValidationIssue(
                    code=DiagnosticCode.MATERIAL_PROPERTY_INCONSISTENT.value,
                    severity=Severity.ERROR,
                    message=f"Poisson's ratio nu ({nu_val}) must satisfy -1 < nu < 0.5.",
                    path="properties.poissons_ratio",
                )
            )

        if not issues:
            if g_prop is not None:
                g_pa = g_prop.quantity.to_quantity().to("pascal").value
                expected_g = e_pa / (2.0 * (1.0 + nu_val))
                if not math.isclose(g_pa, expected_g, rel_tol=rel_tol, abs_tol=abs_tol):
                    issues.append(
                        ValidationIssue(
                            code=DiagnosticCode.MATERIAL_PROPERTY_INCONSISTENT.value,
                            severity=Severity.ERROR,
                            message=(
                                f"Shear modulus G={g_pa} Pa is inconsistent with isotropic "
                                f"E/(2*(1+nu))={expected_g} Pa (rel_tol={rel_tol})."
                            ),
                            path="properties.shear_modulus",
                            expected_condition=f"G = {expected_g} Pa",
                            actual_condition=f"G = {g_pa} Pa",
                            assumptions=("Homogeneous isotropic linear elastic solid.",),
                        )
                    )

            if k_prop is not None:
                k_pa = k_prop.quantity.to_quantity().to("pascal").value
                expected_k = e_pa / (3.0 * (1.0 - 2.0 * nu_val))
                if not math.isclose(k_pa, expected_k, rel_tol=rel_tol, abs_tol=abs_tol):
                    issues.append(
                        ValidationIssue(
                            code=DiagnosticCode.MATERIAL_PROPERTY_INCONSISTENT.value,
                            severity=Severity.ERROR,
                            message=(
                                f"Bulk modulus K={k_pa} Pa is inconsistent with isotropic "
                                f"E/(3*(1-2*nu))={expected_k} Pa (rel_tol={rel_tol})."
                            ),
                            path="properties.bulk_modulus",
                            expected_condition=f"K = {expected_k} Pa",
                            actual_condition=f"K = {k_pa} Pa",
                            assumptions=("Homogeneous isotropic linear elastic solid.",),
                        )
                    )

        has_error = any(i.severity == Severity.ERROR for i in issues)
        return ValidationReport(
            is_valid=not has_error,
            outcome=ValidationOutcome.FAIL if has_error else ValidationOutcome.PASS,
            profile=MaterialModel.LINEAR_ISOTROPIC_ELASTIC.value,
            issues=tuple(issues),
        )
