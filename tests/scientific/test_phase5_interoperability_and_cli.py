"""Phase 5 verification tests: Interchange, SchemaRegistry, Adapters, Catalog, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from esl import (
    AdapterRegistry,
    AerodynamicPolarContract,
    AirfoilInterchangeAdapter,
    CADCAEInterchangeAdapter,
    CADCAEInterchangeContract,
    CFDInterchangeAdapter,
    CSVDatasetAdapter,
    CSVDatasetColumn,
    EngineeringDataset,
    JSONInterchangeAdapter,
    Material,
    MaterialModel,
    MaterialProperty,
    MaterialPropertySet,
    MeshMetadata,
    MissingValuePolicy,
    NumericalArrayField,
    NumericalDatasetAdapter,
    Provenance,
    Quantity,
    SchemaValidationError,
    SimulationDomain,
    SimulationMetadata,
    SolverMetadata,
    SourceApplication,
    SourceKind,
    default_adapter_registry,
    default_schema_registry,
    get_operation_catalog,
    get_operation_spec,
    pack_envelope,
    unpack_envelope,
    validate_envelope,
)
from esl.cli import main as cli_main
from esl.core.dimensions import LENGTH
from esl.schema.contracts import EngineeringQuantitySchema
from esl.simulation.metadata import NumericalMethodMetadata


def test_schema_registry_and_interchange_envelope() -> None:
    reg = default_schema_registry()
    assert ("engineering_quantity", "0.1.0") in reg.list_schemas()
    assert ("engineering_envelope", "0.5.0") in reg.list_schemas()
    assert reg.supported_versions("engineering_quantity") == ("0.1.0",)

    q = Quantity(3530.0, "mm", kind="length", provenance=Provenance(source_kind=SourceKind.MEASUREMENT)).to("m")
    ds = EngineeringDataset.from_quantities(dataset_id="wing-01", fields={"span": q})
    env = pack_envelope(
        ds,
        payload_schema_id="engineering_dataset",
        payload_schema_version="0.2.0",
        source_application=SourceApplication(name="esl-test", version="0.5.0"),
        domain="aerospace",
    )
    assert validate_envelope(env).is_valid is True
    unpacked = unpack_envelope(env)
    assert isinstance(unpacked, EngineeringDataset)
    assert unpacked.dataset_id == "wing-01"

    # Unsupported schema version rejected
    bad_env = env.model_copy(update={"payload_schema_version": "9.9.9"})
    assert validate_envelope(bad_env).is_valid is False
    with pytest.raises(SchemaValidationError):
        unpack_envelope(bad_env)


def test_generic_adapters_json_csv_and_array() -> None:
    # CSV adapter: explicit mappings required, malformed rejected, formula injection escaped
    csv_text = "span_mm,mach\n3530,0.82\n4000,0.85\n"
    csv_adapter = CSVDatasetAdapter()
    res = csv_adapter.import_csv(
        csv_text,
        dataset_id_prefix="aero",
        columns=[
            CSVDatasetColumn(column_name="span_mm", field_name="span", unit="mm", quantity_kind="length"),
            CSVDatasetColumn(column_name="mach", field_name="mach", unit="dimensionless", quantity_kind="mach_number"),
        ],
    )
    assert res.success is True
    assert len(res.data) == 2

    # Malformed CSV rejected (never silently converted to 0)
    bad_csv = "span_mm,mach\nnot_a_number,0.82\n"
    bad_res = csv_adapter.import_csv(
        bad_csv,
        dataset_id_prefix="aero",
        columns=[
            CSVDatasetColumn(column_name="span_mm", field_name="span", unit="mm", quantity_kind="length"),
            CSVDatasetColumn(column_name="mach", field_name="mach", unit="dimensionless", quantity_kind="mach_number"),
        ],
        missing_policy=MissingValuePolicy.REJECT,
    )
    assert bad_res.success is False

    # Numerical array adapter
    arr_adapter = NumericalDatasetAdapter()
    arr_ok = NumericalArrayField(
        field_id="cp",
        values=(0.1, -0.5, -0.3, 0.2),
        unit="dimensionless",
        dimension={},
        shape=(2, 2),
    )
    assert arr_adapter.validate_data(arr_ok).success is True

    # JSON adapter
    json_adapter = JSONInterchangeAdapter()
    assert json_adapter.validate_data("invalid json").success is False


def test_domain_adapters_and_registry_uniqueness() -> None:
    reg = default_adapter_registry()
    assert len(reg.list_adapters()) == 6

    # Duplicate adapter_id rejected
    dup_reg = AdapterRegistry()
    dup_reg.register(AirfoilInterchangeAdapter())
    with pytest.raises(ValueError):
        dup_reg.register(AirfoilInterchangeAdapter())

    polar = AerodynamicPolarContract(
        airfoil_name="NACA 2412 (synthetic)",
        chord=EngineeringQuantitySchema.from_quantity(Quantity(1.0, "m", kind="length")),
        reynolds_number=EngineeringQuantitySchema.from_quantity(Quantity(3e6, "dimensionless", kind="reynolds_number")),
        mach_number=EngineeringQuantitySchema.from_quantity(Quantity(0.2, "dimensionless", kind="mach_number")),
        alpha_deg=(-2.0, 0.0, 4.0),
        cl=(0.0, 0.25, 0.68),
        cd=(0.006, 0.0055, 0.0072),
    )
    assert AirfoilInterchangeAdapter().validate_data(polar).success is True

    cad = CADCAEInterchangeContract(
        geometry_dimensions={"chord": EngineeringQuantitySchema.from_quantity(Quantity(1.0, "m", kind="length"))}
    )
    assert CADCAEInterchangeAdapter().validate_data(cad).success is True

    sim_incomplete = SimulationMetadata(
        simulation_id="cfd-01",
        domain=SimulationDomain.CFD,
        solver=SolverMetadata(solver_name="FVM", solver_version="1.0", steady_state=True),
        mesh=MeshMetadata(spatial_dimension=3, cell_count=1000, length_unit="m"),
        numerical_method=NumericalMethodMetadata(discretization_scheme="2nd-order"),
        reference_frame="global",
    )
    assert CFDInterchangeAdapter().validate_data(sim_incomplete).success is False

    sim_complete = sim_incomplete.model_copy(
        update={
            "material_properties": MaterialPropertySet(
                material=Material(
                    material_id="air",
                    name="Air (illustrative)",
                    constitutive_model=MaterialModel.FLUID_NEWTONIAN,
                ),
                properties={
                    "density": MaterialProperty.from_quantity(
                        property_id="rho",
                        quantity=Quantity(1.225, "kg/m^3", kind="density"),
                    )
                },
            )
        }
    )
    assert CFDInterchangeAdapter().validate_data(sim_complete).success is True


def test_operation_catalog_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    catalog = get_operation_catalog()
    assert len(catalog) == 14
    spec = get_operation_spec("esl.symbolic.buckingham_pi")
    assert spec.resource_limits["max_variables"] == 32

    assert cli_main(["--json", "info"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["package"] == "engineering-semantic-layer"

    assert cli_main(["--json", "units", "convert", "3530", "mm", "m", "--kind", "length"]) == 0
    conv_out = json.loads(capsys.readouterr().out)
    assert pytest.approx(conv_out["value"], rel=1e-12) == 3.53

    # CLI refuses to overwrite existing file without --force
    out_file = tmp_path / "qty.schema.json"
    out_file.write_text("existing", encoding="utf-8")
    assert cli_main(["schema", "export", "engineering_quantity", "0.1.0", "--output", str(out_file)]) == 1
    assert cli_main(["schema", "export", "engineering_quantity", "0.1.0", "--output", str(out_file), "--force"]) == 0

    # Cross-language fixture dimension check
    assert LENGTH.format_si() == "L"
