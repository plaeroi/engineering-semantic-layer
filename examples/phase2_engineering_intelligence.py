"""Phase 2 quick-start example: CompatibilityEngine, Materials, BCs, and Measurements."""

from __future__ import annotations

from esl import (
    BoundaryCondition,
    BoundaryConditionCategory,
    CompatibilityEngine,
    EngineeringDataset,
    Material,
    MaterialModel,
    MaterialProperty,
    MaterialPropertySet,
    Measurement,
    Provenance,
    Quantity,
    SourceKind,
    ValidationProfile,
    VectorMetadata,
    validate,
    validate_boundary_condition,
)
from esl.schema.contracts import EngineeringQuantitySchema


def main() -> None:
    # 1. Domain validation profile (linear isotropic elasticity)
    nu = Quantity(-0.2, "dimensionless", kind="poissons_ratio")
    rep = validate(
        nu,
        profile=ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY,
        context={"constitutive_model": "linear_isotropic_elastic"},
    )
    print(f"Auxetic Poisson's ratio (-0.2): outcome={rep.outcome.value}")

    # 2. Illustrative material property consistency (E = 210 GPa, nu = 0.3)
    steel = MaterialPropertySet(
        material=Material(
            material_id="illustrative-steel",
            name="Illustrative Isotropic Steel",
            constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
        ),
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
                quantity=Quantity(175.0, "GPa", kind="bulk_modulus"),
                constitutive_model=MaterialModel.LINEAR_ISOTROPIC_ELASTIC,
            ),
        },
    )
    print(f"Material consistency: outcome={steel.validate_consistency(rel_tol=1e-6).outcome.value}")

    # 3. Boundary condition validation
    inlet_bc = BoundaryCondition(
        bc_id="inlet-vel",
        category=BoundaryConditionCategory.VELOCITY_INLET,
        domain="fluid_mechanics",
        region_id="inlet",
        quantity=EngineeringQuantitySchema.from_quantity(Quantity(50.0, "m/s", kind="velocity")),
        vector_metadata=VectorMetadata(components=("u", "v", "w"), reference_frame="global_cfd"),
    )
    print(f"Boundary condition valid: {validate_boundary_condition(inlet_bc).is_valid}")

    # 4. Experimental measurement
    meas = Measurement(
        measurement_id="m-01",
        quantity=EngineeringQuantitySchema.from_quantity(
            Quantity(
                298.15,
                "K",
                kind="thermodynamic_temperature",
                provenance=Provenance(source_kind=SourceKind.MEASUREMENT, source_app="LabDAQ"),
            )
        ),
    )
    print(f"Measurement recorded: {meas.measurement_id} ({meas.quantity.value} {meas.quantity.unit})")

    # 5. Dataset compatibility
    ds_a = EngineeringDataset.from_quantities(
        dataset_id="cad",
        fields={"wing_span": Quantity(3530.0, "mm", kind="length")},
    )
    ds_b = EngineeringDataset.from_quantities(
        dataset_id="cfd",
        fields={"span": Quantity(3.53, "m", kind="length")},
    )
    compat = CompatibilityEngine().compare_datasets(ds_a, ds_b, field_mapping={"span": "wing_span"})
    print(f"Dataset compatibility: {compat.status.value}")


if __name__ == "__main__":
    main()
