"""Quick-start demonstration of ESL v0.1.0 core engineering workflows."""

from __future__ import annotations

from esl import (
    DimensionalMismatchError,
    Provenance,
    Quantity,
    QuantityKindMismatchError,
    SourceKind,
    validate,
)


def main() -> None:
    # 1. Geometry scale validation
    span = Quantity(
        3530.0,
        "mm",
        kind="length",
        provenance=Provenance(source_kind=SourceKind.MEASUREMENT, source_app="CAD"),
    )
    span_m = span.to("m")
    print(f"Workflow 1: {span.value} {span.unit} -> {span_m.value} {span_m.unit}")

    # 2. Dimensional mismatch rejection
    pressure = Quantity(101325.0, "Pa", kind="absolute_pressure")
    velocity = Quantity(50.0, "m/s", kind="velocity")
    try:
        _ = pressure + velocity
    except DimensionalMismatchError as exc:
        print(f"Workflow 2 (rejected as expected): {exc}")

    # 3. Temperature semantics
    t_abs = Quantity(25.0, "degC", kind="thermodynamic_temperature").to("K")
    t_diff = Quantity(25.0, "delta_degC", kind="temperature_difference").to("delta_K")
    print(f"Workflow 3: abs={t_abs.value} {t_abs.unit}, diff={t_diff.value} {t_diff.unit}")

    # 5. Semantic incompatibility (torque vs. energy)
    tau = Quantity(100.0, "N*m", kind="torque")
    energy = Quantity(100.0, "J", kind="energy")
    try:
        _ = tau + energy
    except QuantityKindMismatchError as exc:
        print(f"Workflow 5 (rejected as expected): {exc}")

    # Physical constraint validation
    report = validate(Quantity(-5.0, "K", kind="thermodynamic_temperature"))
    print(f"Constraint check (-5 K): is_valid={report.is_valid}, code={report.issues[0].code}")


if __name__ == "__main__":
    main()
