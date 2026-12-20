"""Phase 2 verification tests for material properties and boundary conditions."""

from __future__ import annotations

from esl import (
    BoundaryCondition,
    BoundaryConditionCategory,
    DiagnosticCode,
    Material,
    MaterialModel,
    MaterialProperty,
    MaterialPropertySet,
    Quantity,
    ValidationOutcome,
    VectorMetadata,
    validate_boundary_condition,
)
from esl.schema.contracts import EngineeringQuantitySchema


def test_isotropic_elastic_material_consistency_analytical_reference() -> None:
    """Illustrative reference: E = 210 GPa, nu = 0.3 -> G ~= 80.76923077 GPa, K = 175 GPa."""
    mat = Material(
        material_id="mat-steel-illustrative",
        name="Illustrative Isotropic Steel",
        constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
    )
    props = MaterialPropertySet(
        material=mat,
        properties={
            "youngs_modulus": MaterialProperty.from_quantity(
                property_id="E",
                quantity=Quantity(210.0, "GPa", kind="youngs_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
            "poissons_ratio": MaterialProperty.from_quantity(
                property_id="nu",
                quantity=Quantity(0.3, "dimensionless", kind="poissons_ratio"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
            "shear_modulus": MaterialProperty.from_quantity(
                property_id="G",
                quantity=Quantity(80.76923077e9, "Pa", kind="shear_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
            "bulk_modulus": MaterialProperty.from_quantity(
                property_id="K",
                quantity=Quantity(175_000.0, "MPa", kind="bulk_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
        },
    )
    report = props.validate_consistency(rel_tol=1e-6)
    assert report.is_valid is True
    assert report.outcome == ValidationOutcome.PASS

    # Inconsistent G triggers MATERIAL_PROPERTY_INCONSISTENT
    bad_props = MaterialPropertySet(
        material=mat,
        properties={
            **props.properties,
            "shear_modulus": MaterialProperty.from_quantity(
                property_id="G",
                quantity=Quantity(50.0, "GPa", kind="shear_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
        },
    )
    bad_report = bad_props.validate_consistency(rel_tol=1e-6)
    assert bad_report.is_valid is False
    assert bad_report.issues[0].code == DiagnosticCode.MATERIAL_PROPERTY_INCONSISTENT.value


def test_anisotropic_material_skips_isotropic_relations() -> None:
    mat = Material(
        material_id="mat-cfrp",
        name="Illustrative Anisotropic Composite",
        constitutive_model=MaterialModel.ANISOTROPIC,
    )
    props = MaterialPropertySet(
        material=mat,
        properties={
            "youngs_modulus": MaterialProperty.from_quantity(
                property_id="E1",
                quantity=Quantity(140.0, "GPa", kind="youngs_modulus"),
                constitutive_model=MaterialModel.ANISOTROPIC,
            ),
        },
    )
    report = props.validate_consistency()
    assert report.outcome == ValidationOutcome.NOT_APPLICABLE
    assert report.issues[0].code == DiagnosticCode.MATERIAL_MODEL_INCOMPATIBLE.value


def test_boundary_condition_validation_rules() -> None:
    valid_p = BoundaryCondition(
        bc_id="outlet-p",
        category=BoundaryConditionCategory.STATIC_PRESSURE,
        domain="fluid_mechanics",
        region_id="outlet",
        quantity=EngineeringQuantitySchema.from_quantity(
            Quantity(101325.0, "Pa", kind="static_pressure")
        ),
    )
    assert validate_boundary_condition(valid_p).is_valid is True

    # Velocity supplied to static pressure boundary -> FAIL
    bad_p = BoundaryCondition(
        bc_id="bad-p",
        category=BoundaryConditionCategory.STATIC_PRESSURE,
        domain="fluid_mechanics",
        region_id="outlet",
        quantity=EngineeringQuantitySchema.from_quantity(Quantity(50.0, "m/s", kind="velocity")),
    )
    rep_bad = validate_boundary_condition(bad_p)
    assert rep_bad.is_valid is False
    assert rep_bad.issues[0].code == DiagnosticCode.BOUNDARY_CONDITION_INVALID.value

    # Temperature supplied to heat-flux boundary -> FAIL
    bad_hf = BoundaryCondition(
        bc_id="bad-hf",
        category=BoundaryConditionCategory.HEAT_FLUX,
        domain="thermodynamics",
        region_id="wall-1",
        quantity=EngineeringQuantitySchema.from_quantity(
            Quantity(300.0, "K", kind="thermodynamic_temperature")
        ),
    )
    assert validate_boundary_condition(bad_hf).is_valid is False

    # Vector boundary without VectorMetadata -> INSUFFICIENT_CONTEXT
    inlet_no_vec = BoundaryCondition(
        bc_id="inlet-v",
        category=BoundaryConditionCategory.VELOCITY_INLET,
        domain="fluid_mechanics",
        region_id="inlet",
        quantity=EngineeringQuantitySchema.from_quantity(Quantity(20.0, "m/s", kind="velocity")),
    )
    rep_vec = validate_boundary_condition(inlet_no_vec)
    assert rep_vec.outcome == ValidationOutcome.INSUFFICIENT_CONTEXT

    inlet_with_vec = BoundaryCondition(
        bc_id="inlet-v",
        category=BoundaryConditionCategory.VELOCITY_INLET,
        domain="fluid_mechanics",
        region_id="inlet",
        quantity=EngineeringQuantitySchema.from_quantity(Quantity(20.0, "m/s", kind="velocity")),
        vector_metadata=VectorMetadata(components=("u", "v", "w"), reference_frame="global_cfd"),
    )
    assert validate_boundary_condition(inlet_with_vec).is_valid is True
