"""Phase 5 example: Interchange Envelopes, CSV/Airfoil/CFD Adapters, Catalog, and CLI."""

from __future__ import annotations

from esl import (
    AerodynamicPolarContract,
    AirfoilInterchangeAdapter,
    CSVDatasetAdapter,
    CSVDatasetColumn,
    EngineeringDataset,
    Quantity,
    SourceApplication,
    default_schema_registry,
    get_operation_catalog,
    pack_envelope,
    unpack_envelope,
    validate_envelope,
)
from esl.schema.contracts import EngineeringQuantitySchema


def main() -> None:
    # 1. Pack & validate EngineeringEnvelope
    span = Quantity(3530.0, "mm", kind="length").to("m")
    ds = EngineeringDataset.from_quantities(dataset_id="wing-01", fields={"span": span})
    env = pack_envelope(
        ds,
        payload_schema_id="engineering_dataset",
        payload_schema_version="0.2.0",
        source_application=SourceApplication(name="esl-example", version="0.5.0"),
        domain="aerospace",
    )
    print(f"Envelope valid: {validate_envelope(env).is_valid}")
    unpacked = unpack_envelope(env)
    print(f"Unpacked dataset_id: {unpacked.dataset_id}")  # type: ignore[attr-defined]

    # 2. CSV adapter import with explicit units
    csv_res = CSVDatasetAdapter().import_csv(
        "span_mm,mach\n3530,0.82\n",
        dataset_id_prefix="flight",
        columns=[
            CSVDatasetColumn(column_name="span_mm", field_name="span", unit="mm", quantity_kind="length"),
            CSVDatasetColumn(column_name="mach", field_name="mach", unit="dimensionless", quantity_kind="mach_number"),
        ],
    )
    print(f"CSV imported rows: {len(csv_res.data)}")

    # 3. Synthetic Airfoil polar interchange
    polar = AerodynamicPolarContract(
        airfoil_name="NACA 0012 (synthetic)",
        chord=EngineeringQuantitySchema.from_quantity(Quantity(1.0, "m", kind="length")),
        reynolds_number=EngineeringQuantitySchema.from_quantity(Quantity(1e6, "dimensionless", kind="reynolds_number")),
        mach_number=EngineeringQuantitySchema.from_quantity(Quantity(0.15, "dimensionless", kind="mach_number")),
        alpha_deg=(0.0, 4.0),
        cl=(0.0, 0.44),
        cd=(0.005, 0.0065),
    )
    print(f"Airfoil polar valid: {AirfoilInterchangeAdapter().validate_data(polar).success}")

    # 4. Schema registry & operation catalog counts
    print(f"Registered schemas: {len(default_schema_registry().list_schemas())}")
    print(f"Catalog operations: {len(get_operation_catalog())}")


if __name__ == "__main__":
    main()
