"""Scientific verification tests covering ESL reference workflows and physical rules."""

from __future__ import annotations

import math

import pytest

from esl import (
    DimensionalMismatchError,
    PhysicalConstraintError,
    Provenance,
    Quantity,
    QuantityKindMismatchError,
    SourceKind,
    UnitConversionError,
    ValidationStatus,
    validate,
)


def test_workflow_1_geometry_scale_validation() -> None:
    """Wing span 3530 mm -> 3.53 m with provenance preserved."""
    span = Quantity(
        value=3530.0,
        unit="mm",
        kind="length",
        provenance=Provenance(source_kind=SourceKind.MEASUREMENT, source_app="CAD"),
    )
    span_m = span.to("m")

    assert math.isclose(span_m.value, 3.53, rel_tol=1e-12, abs_tol=0.0)
    assert span_m.unit == "meter"
    assert span_m.quantity_kind == "length"
    assert span_m.provenance.original_value == 3530.0
    assert span_m.provenance.original_unit == "millimeter"
    assert span_m.provenance.source_app == "CAD"
    assert [entry.operation for entry in span_m.provenance.history] == ["create", "convert"]
    # Original immutable quantity remains unchanged
    assert span.value == 3530.0
    assert span.unit == "millimeter"


def test_workflow_2_dimensional_mismatch_rejected() -> None:
    """Pressure (Pa) + Velocity (m/s) must be rejected with structured diagnostics."""
    pressure = Quantity(101325.0, "Pa", kind="absolute_pressure")
    velocity = Quantity(50.0, "m/s", kind="velocity")

    with pytest.raises(DimensionalMismatchError) as exc_info:
        _ = pressure + velocity

    assert exc_info.value.issue is not None
    assert exc_info.value.issue.code == "dimension.mismatch"


def test_workflow_3_temperature_semantics() -> None:
    """Absolute temperature vs. temperature difference must be treated distinctly."""
    t_abs = Quantity(25.0, "degC", kind="thermodynamic_temperature")
    t_abs_k = t_abs.to("K")
    assert math.isclose(t_abs_k.value, 298.15, rel_tol=1e-12, abs_tol=0.0)

    t_diff = Quantity(25.0, "delta_degC", kind="temperature_difference")
    t_diff_k = t_diff.to("delta_K")
    assert math.isclose(t_diff_k.value, 25.0, rel_tol=1e-12, abs_tol=0.0)

    # Cannot construct temperature_difference with affine unit degC
    with pytest.raises(UnitConversionError):
        Quantity(25.0, "degC", kind="temperature_difference")

    # Cannot add two absolute temperatures
    t_abs_2 = Quantity(10.0, "degC", kind="thermodynamic_temperature")
    with pytest.raises(UnitConversionError):
        _ = t_abs + t_abs_2

    # Subtracting two absolute temperatures yields a temperature_difference
    dt = t_abs - t_abs_2
    assert dt.quantity_kind == "temperature_difference"
    assert math.isclose(dt.to("delta_K").value, 15.0, rel_tol=1e-12)

    # Scaling an affine temperature is physically meaningless
    with pytest.raises(UnitConversionError):
        _ = 2.0 * t_abs


def test_workflow_5_semantic_incompatibility_torque_vs_energy() -> None:
    """Torque (N*m) and Energy (J) share dimensions but are semantically incompatible."""
    tau = Quantity(100.0, "N*m", kind="torque")
    energy = Quantity(100.0, "J", kind="energy")

    assert tau.dimension == energy.dimension
    assert tau != energy

    with pytest.raises(QuantityKindMismatchError) as exc_info:
        _ = tau + energy
    assert exc_info.value.issue is not None
    assert exc_info.value.issue.code == "quantity_kind.incompatible"

    # Multiplying force * length yields ambiguous kind=None until explicitly assigned
    force = Quantity(10.0, "N", kind="force")
    lever = Quantity(2.0, "m", kind="length")
    product = force * lever
    assert product.quantity_kind is None
    assert product.as_kind("torque").quantity_kind == "torque"


def test_physical_constraint_rules_and_assumptions() -> None:
    """Absolute temperature < 0 K is invalid; gauge pressure < 0 Pa is permitted."""
    sub_zero_k = Quantity(-5.0, "K", kind="thermodynamic_temperature")
    report = validate(sub_zero_k)
    assert report.is_valid is False
    assert len(report.issues) == 1
    assert report.issues[0].code == "thermo.absolute_temperature.non_negative"
    assert len(report.issues[0].assumptions) > 0
    assert len(report.issues[0].limitations) > 0

    with pytest.raises(PhysicalConstraintError):
        Quantity(-5.0, "K", kind="thermodynamic_temperature", validate=True)

    valid_k = Quantity(300.0, "K", kind="thermodynamic_temperature", validate=True)
    assert valid_k.validation_status == ValidationStatus.VALID

    # Gauge pressure may be negative (vacuum/suction)
    neg_gauge = Quantity(-10_000.0, "Pa", kind="gauge_pressure")
    assert validate(neg_gauge).is_valid is True

    # Absolute pressure cannot be negative
    neg_abs = Quantity(-10.0, "Pa", kind="absolute_pressure")
    assert validate(neg_abs).is_valid is False


@pytest.mark.parametrize("bad_val", [math.nan, math.inf, -math.inf])
def test_non_finite_quantity_construction_rejected(bad_val: float) -> None:
    with pytest.raises(ValueError):
        Quantity(bad_val, "m", kind="length")


def test_boolean_value_rejected() -> None:
    with pytest.raises(TypeError):
        Quantity(True, "m", kind="length")  # type: ignore[arg-type]


def test_temperature_abs_plus_minus_diff_and_degf_subtraction() -> None:
    t_c = Quantity(25.0, "degC", kind="thermodynamic_temperature")
    dt_c = Quantity(10.0, "delta_degC", kind="temperature_difference")

    t_plus = t_c + dt_c
    assert t_plus.quantity_kind == "thermodynamic_temperature"
    assert t_plus.unit == "degree_Celsius"
    assert math.isclose(t_plus.value, 35.0, rel_tol=1e-12)

    t_comm = dt_c + t_c
    assert t_comm.quantity_kind == "thermodynamic_temperature"
    assert math.isclose(t_comm.value, 35.0, rel_tol=1e-12)

    t_minus = t_c - dt_c
    assert t_minus.quantity_kind == "thermodynamic_temperature"
    assert math.isclose(t_minus.value, 15.0, rel_tol=1e-12)

    # Subtracting absolute temperature from temperature difference is physically invalid
    with pytest.raises(QuantityKindMismatchError):
        _ = dt_c - t_c

    # Fahrenheit subtraction preserves delta_degree_Fahrenheit
    df = Quantity(68.0, "degF", kind="thermodynamic_temperature") - Quantity(
        50.0, "degF", kind="thermodynamic_temperature"
    )
    assert df.quantity_kind == "temperature_difference"
    assert df.unit == "delta_degree_Fahrenheit"
    assert math.isclose(df.value, 18.0, rel_tol=1e-12)


def test_as_kind_rejects_relabeling_existing_kind() -> None:
    tau = Quantity(100.0, "N*m", kind="torque")
    with pytest.raises(QuantityKindMismatchError):
        tau.as_kind("energy")

    p_abs = Quantity(101325.0, "Pa", kind="absolute_pressure")
    with pytest.raises(QuantityKindMismatchError):
        p_abs.as_kind("gauge_pressure")

    # Idempotent assignment of the same kind is allowed
    assert tau.as_kind("torque").quantity_kind == "torque"


def test_length_squared_and_cubed_infer_area_and_volume() -> None:
    length = Quantity(10.0, "m", kind="length")
    area = length ** 2
    volume = length ** 3
    dimless = length ** 0

    assert area.quantity_kind == "area"
    assert math.isclose(area.value, 100.0, rel_tol=1e-12)
    assert volume.quantity_kind == "volume"
    assert math.isclose(volume.value, 1000.0, rel_tol=1e-12)
    assert dimless.quantity_kind == "dimensionless"
    assert math.isclose(dimless.value, 1.0, rel_tol=1e-12)


def test_validate_normalizes_non_si_units() -> None:
    # -500 degF is below 0 K (~ -459.67 degF)
    assert validate(Quantity(-500.0, "degF", kind="thermodynamic_temperature")).is_valid is False
    assert validate(Quantity(-1.0, "psi", kind="absolute_pressure")).is_valid is False
    assert validate(Quantity(-1.0, "psi", kind="gauge_pressure")).is_valid is True
