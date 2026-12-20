"""Phase 2 verification tests for CompatibilityEngine, Measurements, and Datasets."""

from __future__ import annotations

import pytest

from esl import (
    CompatibilityEngine,
    CompatibilityStatus,
    DeclaredUncertainty,
    DiagnosticCode,
    EngineeringDataset,
    InstrumentMetadata,
    Measurement,
    MeasurementSeries,
    Provenance,
    Quantity,
    SchemaValidationError,
    SourceKind,
)
from esl.schema.contracts import EngineeringQuantitySchema


def test_compatibility_engine_scenarios_without_mutation() -> None:
    engine = CompatibilityEngine()

    q_mm = Quantity(3530.0, "mm", kind="length")
    q_m = Quantity(3.53, "m", kind="length")
    rep_conv = engine.compare_quantities(q_m, q_mm)
    assert rep_conv.status == CompatibilityStatus.CONVERSION_REQUIRED
    assert rep_conv.is_compatible is True
    assert q_mm.unit == "millimeter"  # No silent mutation

    # Incompatible dimensions
    rep_dim = engine.compare_quantities(
        Quantity(101325.0, "Pa", kind="absolute_pressure"),
        Quantity(50.0, "m/s", kind="velocity"),
    )
    assert rep_dim.status == CompatibilityStatus.INCOMPATIBLE
    assert rep_dim.issues[0].code == DiagnosticCode.DIMENSION_MISMATCH.value

    # Torque vs energy
    rep_sem = engine.compare_quantities(
        Quantity(100.0, "N*m", kind="torque"),
        Quantity(100.0, "J", kind="energy"),
    )
    assert rep_sem.status == CompatibilityStatus.INCOMPATIBLE
    assert rep_sem.issues[0].code == DiagnosticCode.QUANTITY_KIND_MISMATCH.value

    # Gauge vs absolute pressure without reference pressure
    p_abs = Quantity(101325.0, "Pa", kind="absolute_pressure")
    p_gauge = Quantity(0.0, "Pa", kind="gauge_pressure")
    rep_no_ref = engine.compare_quantities(p_abs, p_gauge)
    assert rep_no_ref.status == CompatibilityStatus.INSUFFICIENT_INFORMATION
    assert rep_no_ref.issues[0].code == DiagnosticCode.REFERENCE_PRESSURE_REQUIRED.value

    # With reference pressure
    rep_with_ref = engine.compare_quantities(p_abs, p_gauge, reference_pressure=p_abs)
    assert rep_with_ref.status == CompatibilityStatus.CONVERSION_REQUIRED

    # Different reference frames -> UNSUPPORTED in Phase 2
    rep_frame = engine.compare_quantities(
        q_m, q_m, left_frame="body_fixed", right_frame="earth_fixed"
    )
    assert rep_frame.status == CompatibilityStatus.UNSUPPORTED
    assert rep_frame.issues[0].code == DiagnosticCode.REFERENCE_FRAME_MISMATCH.value


def test_measurement_roundtrip_and_invariants() -> None:
    q = Quantity(
        298.15,
        "K",
        kind="thermodynamic_temperature",
        provenance=Provenance(source_kind=SourceKind.MEASUREMENT, source_app="WindTunnelDAQ"),
    )
    m = Measurement(
        measurement_id="meas-001",
        quantity=EngineeringQuantitySchema.from_quantity(q),
        instrument=InstrumentMetadata(instrument_id="tc-01", name="Type-K Thermocouple"),
        uncertainty=DeclaredUncertainty(
            standard_uncertainty=EngineeringQuantitySchema.from_quantity(
                Quantity(0.5, "delta_K", kind="temperature_difference")
            ),
            coverage_factor=2.0,
            assumptions=("Normal error distribution assumed by caller.",),
        ),
    )
    series = MeasurementSeries(series_id="run-01", measurements=(m,))
    restored = MeasurementSeries.model_validate_json(series.model_dump_json())
    assert restored == series

    # Non-measurement source_kind rejected for Measurement
    q_solver = Quantity(
        298.15,
        "K",
        kind="thermodynamic_temperature",
        provenance=Provenance(source_kind=SourceKind.SOLVER),
    )
    with pytest.raises(SchemaValidationError):
        Measurement(
            measurement_id="meas-bad",
            quantity=EngineeringQuantitySchema.from_quantity(q_solver),
        )


def test_dataset_compatibility_and_field_mismatch() -> None:
    ds_cad = EngineeringDataset.from_quantities(
        dataset_id="cad-wing",
        fields={"wing_span": Quantity(3530.0, "mm", kind="length")},
        conditions={"temperature_K": 293.15},
    )
    ds_cfd = EngineeringDataset.from_quantities(
        dataset_id="cfd-mesh",
        fields={"span": Quantity(3.53, "m", kind="length")},
        conditions={"temperature_K": 293.15},
    )
    engine = CompatibilityEngine()
    rep = engine.compare_datasets(ds_cad, ds_cfd, field_mapping={"span": "wing_span"})
    assert rep.status == CompatibilityStatus.CONVERSION_REQUIRED
    assert rep.is_compatible is True

    # Missing mapped field -> INCOMPATIBLE
    rep_missing = engine.compare_datasets(ds_cad, ds_cfd)
    assert rep_missing.status == CompatibilityStatus.INCOMPATIBLE
