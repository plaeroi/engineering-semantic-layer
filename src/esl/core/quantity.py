"""Immutable Engineering Quantity representation and checked operations."""

from __future__ import annotations

import math
from typing import Any

from esl.core.diagnostics import (
    DimensionalMismatchError,
    QuantityKindMismatchError,
    Severity,
    UnitConversionError,
    ValidationIssue,
    ValidationReport,
    ValidationStatus,
)
from esl.core.dimensions import DimensionVector
from esl.core.quantity_kinds import (
    check_additive_kind_compatibility,
    get_quantity_kind,
    infer_multiplicative_kind,
    infer_power_kind,
)
from esl.core.units import (
    combine_units_div,
    combine_units_mul,
    combine_units_pow,
    convert_value,
    parse_unit,
)
from esl.provenance.records import Provenance, ProvenanceEntry, ProvenanceRecord, SourceKind


def _offset_unit_to_delta(canonical_unit: str) -> str:
    # Multiplicative temperature units already measure differences on their
    # own scale (e.g. millikelvin and Rankine); only affine units need mapping.
    return {
        "degree_Celsius": "delta_degC",
        "degree_Fahrenheit": "delta_degF",
    }.get(canonical_unit, canonical_unit)


def _validate_finite_number(value: int | float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Quantity value must be int or float, got {type(value).__name__}.")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"Quantity value must be finite, got {value!r}.")
    return fval


class Quantity:
    """Immutable engineering quantity with unit, SI dimension, quantity kind, and provenance."""

    __slots__ = (
        "_dimension",
        "_provenance",
        "_quantity_kind",
        "_unit",
        "_unit_symbol",
        "_validation_status",
        "_value",
    )

    def __init__(
        self,
        value: int | float,
        unit: str,
        *,
        kind: str | None = None,
        provenance: Provenance | ProvenanceRecord | None = None,
        validation_status: ValidationStatus = ValidationStatus.UNVALIDATED,
        validate: bool = False,
    ) -> None:
        fval = _validate_finite_number(value)
        unit_info = parse_unit(unit)

        if kind is not None:
            kind_spec = get_quantity_kind(kind)
            if kind_spec.dimension != unit_info.dimension:
                raise DimensionalMismatchError(
                    f"Unit '{unit}' ({unit_info.dimension.format_si()}) does not match "
                    f"dimension of quantity kind '{kind}' ({kind_spec.dimension.format_si()}).",
                    issue=ValidationIssue(
                        code="dimension.kind_mismatch",
                        severity=Severity.ERROR,
                        message=(
                            f"Unit '{unit}' has dimension {unit_info.dimension.format_si()}, "
                            f"expected {kind_spec.dimension.format_si()} for '{kind}'."
                        ),
                        context={"unit": unit, "quantity_kind": kind},
                    ),
                )
            is_delta_unit = "delta_" in unit_info.canonical_name
            if kind == "temperature_difference" and unit_info.is_offset:
                raise UnitConversionError(
                    f"Affine unit '{unit}' cannot be used for 'temperature_difference'; "
                    "use a differential unit such as 'delta_degC', 'delta_degF', or 'delta_K'.",
                    issue=ValidationIssue(
                        code="unit.affine_for_differential_kind",
                        severity=Severity.ERROR,
                        message=f"Affine unit '{unit}' is invalid for 'temperature_difference'.",
                        context={"unit": unit, "quantity_kind": kind},
                    ),
                )
            if kind == "thermodynamic_temperature" and is_delta_unit:
                raise UnitConversionError(
                    f"Differential unit '{unit}' cannot be used for 'thermodynamic_temperature'.",
                    issue=ValidationIssue(
                        code="unit.differential_for_affine_kind",
                        severity=Severity.ERROR,
                        message=f"Differential unit '{unit}' is invalid for 'thermodynamic_temperature'.",
                        context={"unit": unit, "quantity_kind": kind},
                    ),
                )

        if isinstance(provenance, ProvenanceRecord):
            prov_record = provenance
        elif isinstance(provenance, Provenance):
            prov_record = ProvenanceRecord(
                source_kind=provenance.source_kind,
                source_app=provenance.source_app,
                source_dataset=provenance.source_dataset,
                original_value=fval,
                original_unit=unit_info.canonical_name,
                history=(
                    ProvenanceEntry(
                        operation="create",
                        to_unit=unit_info.canonical_name,
                        to_value=fval,
                        note=provenance.note,
                    ),
                ),
            )
        else:
            prov_record = ProvenanceRecord(
                source_kind=SourceKind.USER_INPUT,
                original_value=fval,
                original_unit=unit_info.canonical_name,
                history=(
                    ProvenanceEntry(
                        operation="create",
                        to_unit=unit_info.canonical_name,
                        to_value=fval,
                    ),
                ),
            )

        self._value = fval
        self._unit = unit_info.canonical_name
        self._unit_symbol = unit_info.symbol
        self._dimension = unit_info.dimension
        self._quantity_kind = kind
        self._provenance = prov_record
        self._validation_status = validation_status

        if validate:
            from esl.validation.rules import validate as run_validate

            report = run_validate(self, raise_on_error=True)
            self._validation_status = (
                ValidationStatus.VALID if report.is_valid else ValidationStatus.INVALID
            )

    @property
    def value(self) -> float:
        return self._value

    @property
    def unit(self) -> str:
        return self._unit

    @property
    def unit_symbol(self) -> str:
        return self._unit_symbol

    @property
    def dimension(self) -> DimensionVector:
        return self._dimension

    @property
    def quantity_kind(self) -> str | None:
        return self._quantity_kind

    @property
    def provenance(self) -> ProvenanceRecord:
        return self._provenance

    @property
    def validation_status(self) -> ValidationStatus:
        return self._validation_status

    def to(self, target_unit: str) -> Quantity:
        """Return a new Quantity converted to `target_unit`, preserving provenance."""
        new_val, dst_info = convert_value(self._value, self._unit, target_unit)
        if self._quantity_kind == "temperature_difference" and dst_info.is_offset:
            raise UnitConversionError(
                f"Cannot convert 'temperature_difference' to affine unit '{target_unit}'.",
                issue=ValidationIssue(
                    code="unit.affine_for_differential_kind",
                    severity=Severity.ERROR,
                    message=f"Cannot convert differential temperature to affine unit '{target_unit}'.",
                ),
            )
        new_prov = self._provenance.append(
            ProvenanceEntry(
                operation="convert",
                from_unit=self._unit,
                to_unit=dst_info.canonical_name,
                from_value=self._value,
                to_value=new_val,
            )
        )
        return Quantity(
            value=new_val,
            unit=dst_info.canonical_name,
            kind=self._quantity_kind,
            provenance=new_prov,
            validation_status=self._validation_status,
        )

    def as_kind(self, kind: str) -> Quantity:
        """Assign an explicit `quantity_kind` to an unassigned (`kind=None`) Quantity."""
        if self._quantity_kind is not None and self._quantity_kind != kind:
            raise QuantityKindMismatchError(
                f"Cannot relabel quantity of kind '{self._quantity_kind}' to '{kind}'; "
                ".as_kind() is only permitted for unassigned (kind=None) quantities.",
                issue=ValidationIssue(
                    code="quantity_kind.relabel_forbidden",
                    severity=Severity.ERROR,
                    message=(
                        f"Cannot relabel '{self._quantity_kind}' to '{kind}' without an "
                        "explicit physical transformation."
                    ),
                    context={"current_kind": self._quantity_kind, "target_kind": kind},
                ),
            )
        new_prov = self._provenance.append(
            ProvenanceEntry(
                operation="assign_kind",
                from_unit=self._unit,
                to_unit=self._unit,
                from_value=self._value,
                to_value=self._value,
                note=f"Assigned quantity_kind={kind!r}",
            )
        )
        return Quantity(
            value=self._value,
            unit=self._unit,
            kind=kind,
            provenance=new_prov,
            validation_status=ValidationStatus.UNVALIDATED,
        )

    def validate(self, *, raise_on_error: bool = False) -> ValidationReport:
        """Run physical constraint validation on this quantity."""
        from esl.validation.rules import validate as run_validate

        return run_validate(self, raise_on_error=raise_on_error)

    def _check_additive_operands(self, other: Quantity, op_name: str) -> str | None:
        if self._dimension != other._dimension:
            raise DimensionalMismatchError(
                f"Cannot {op_name} quantities with incompatible dimensions: "
                f"{self._dimension.format_si()} and {other._dimension.format_si()}.",
                issue=ValidationIssue(
                    code="dimension.mismatch",
                    severity=Severity.ERROR,
                    message=(
                        f"Incompatible dimensions for {op_name}: "
                        f"'{self._unit}' ({self._dimension.format_si()}) vs "
                        f"'{other._unit}' ({other._dimension.format_si()})."
                    ),
                    context={"op": op_name, "left_unit": self._unit, "right_unit": other._unit},
                ),
            )
        return check_additive_kind_compatibility(self._quantity_kind, other._quantity_kind)

    def __add__(self, other: object) -> Quantity:
        if not isinstance(other, Quantity):
            return NotImplemented
        if (
            self._quantity_kind == "thermodynamic_temperature"
            and other._quantity_kind == "temperature_difference"
        ):
            delta_unit = _offset_unit_to_delta(self._unit)
            other_delta = other.to(delta_unit)
            result_val = self._value + other_delta._value
            return Quantity(
                result_val,
                self._unit,
                kind="thermodynamic_temperature",
                provenance=self._provenance.append(
                    ProvenanceEntry(
                        operation="add",
                        to_unit=self._unit,
                        to_value=result_val,
                        note=f"{self._value} {self._unit} + {other._value} {other._unit}",
                    ),
                    source_kind=SourceKind.DERIVED,
                ),
            )
        if (
            self._quantity_kind == "temperature_difference"
            and other._quantity_kind == "thermodynamic_temperature"
        ):
            return other.__add__(self)

        result_kind = self._check_additive_operands(other, "add")
        if result_kind == "thermodynamic_temperature" or (
            parse_unit(self._unit).is_offset and parse_unit(other._unit).is_offset
        ):
            raise UnitConversionError(
                "Adding two absolute temperatures is physically undefined; "
                "add a 'temperature_difference' instead.",
                issue=ValidationIssue(
                    code="unit.affine_addition_forbidden",
                    severity=Severity.ERROR,
                    message="Adding two absolute temperatures is physically undefined.",
                ),
            )
        other_converted = other.to(self._unit)
        result_val = self._value + other_converted._value
        new_prov = self._provenance.append(
            ProvenanceEntry(
                operation="add",
                to_unit=self._unit,
                to_value=result_val,
                note=f"{self._value} {self._unit} + {other._value} {other._unit}",
            ),
            source_kind=SourceKind.DERIVED,
        )
        return Quantity(
            result_val,
            self._unit,
            kind=result_kind,
            provenance=new_prov,
        )

    def __sub__(self, other: object) -> Quantity:
        if not isinstance(other, Quantity):
            return NotImplemented
        if (
            self._quantity_kind == "thermodynamic_temperature"
            and other._quantity_kind == "temperature_difference"
        ):
            delta_unit = _offset_unit_to_delta(self._unit)
            other_delta = other.to(delta_unit)
            result_val = self._value - other_delta._value
            return Quantity(
                result_val,
                self._unit,
                kind="thermodynamic_temperature",
                provenance=self._provenance.append(
                    ProvenanceEntry(
                        operation="subtract",
                        to_unit=self._unit,
                        to_value=result_val,
                        note=f"{self._value} {self._unit} - {other._value} {other._unit}",
                    ),
                    source_kind=SourceKind.DERIVED,
                ),
            )

        result_kind = self._check_additive_operands(other, "subtract")
        other_converted = other.to(self._unit)
        result_val = self._value - other_converted._value
        out_unit = self._unit
        if result_kind == "thermodynamic_temperature":
            result_kind = "temperature_difference"
            if parse_unit(self._unit).is_offset:
                out_unit = _offset_unit_to_delta(self._unit)
        new_prov = self._provenance.append(
            ProvenanceEntry(
                operation="subtract",
                to_unit=out_unit,
                to_value=result_val,
                note=f"{self._value} {self._unit} - {other._value} {other._unit}",
            ),
            source_kind=SourceKind.DERIVED,
        )
        return Quantity(
            result_val,
            out_unit,
            kind=result_kind,
            provenance=new_prov,
        )

    def __mul__(self, other: object) -> Quantity:
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            fscalar = _validate_finite_number(other)
            if parse_unit(self._unit).is_offset:
                raise UnitConversionError(
                    f"Cannot multiply affine unit '{self._unit}' by a scalar.",
                    issue=ValidationIssue(
                        code="unit.offset_scaling_forbidden",
                        severity=Severity.ERROR,
                        message="Scaling an affine temperature is physically undefined.",
                    ),
                )
            res = self._value * fscalar
            return Quantity(
                res,
                self._unit,
                kind=self._quantity_kind,
                provenance=self._provenance.append(
                    ProvenanceEntry(operation="scale", to_unit=self._unit, to_value=res),
                    source_kind=SourceKind.DERIVED,
                ),
            )
        if isinstance(other, Quantity):
            unit_info = combine_units_mul(self._unit, other._unit)
            res = self._value * other._value
            result_kind = infer_multiplicative_kind(self._quantity_kind, "mul", other._quantity_kind)
            return Quantity(
                res,
                unit_info.canonical_name,
                kind=result_kind,
                provenance=self._provenance.append(
                    ProvenanceEntry(
                        operation="multiply",
                        to_unit=unit_info.canonical_name,
                        to_value=res,
                        note=f"({self._unit}) * ({other._unit})",
                    ),
                    source_kind=SourceKind.DERIVED,
                ),
            )
        return NotImplemented

    def __rmul__(self, other: object) -> Quantity:
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return self.__mul__(other)
        return NotImplemented

    def __truediv__(self, other: object) -> Quantity:
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            fscalar = _validate_finite_number(other)
            if fscalar == 0.0:
                raise ZeroDivisionError("Cannot divide Quantity by zero.")
            if parse_unit(self._unit).is_offset:
                raise UnitConversionError(
                    f"Cannot divide affine unit '{self._unit}' by a scalar.",
                    issue=ValidationIssue(
                        code="unit.offset_scaling_forbidden",
                        severity=Severity.ERROR,
                        message="Scaling an affine temperature is physically undefined.",
                    ),
                )
            res = self._value / fscalar
            return Quantity(
                res,
                self._unit,
                kind=self._quantity_kind,
                provenance=self._provenance.append(
                    ProvenanceEntry(operation="scale", to_unit=self._unit, to_value=res),
                    source_kind=SourceKind.DERIVED,
                ),
            )
        if isinstance(other, Quantity):
            if other._value == 0.0:
                raise ZeroDivisionError("Cannot divide by a zero-valued Quantity.")
            unit_info = combine_units_div(self._unit, other._unit)
            res = self._value / other._value
            result_kind = infer_multiplicative_kind(self._quantity_kind, "div", other._quantity_kind)
            return Quantity(
                res,
                unit_info.canonical_name,
                kind=result_kind,
                provenance=self._provenance.append(
                    ProvenanceEntry(
                        operation="divide",
                        to_unit=unit_info.canonical_name,
                        to_value=res,
                        note=f"({self._unit}) / ({other._unit})",
                    ),
                    source_kind=SourceKind.DERIVED,
                ),
            )
        return NotImplemented

    def __pow__(self, exponent: int) -> Quantity:
        if isinstance(exponent, bool) or not isinstance(exponent, int):
            raise TypeError("Quantity exponent must be an integer in v0.1.0.")
        unit_info = combine_units_pow(self._unit, exponent)
        res = self._value ** exponent
        if not math.isfinite(res):
            raise ValueError("Quantity exponentiation produced a non-finite value.")
        return Quantity(
            res,
            unit_info.canonical_name,
            kind=infer_power_kind(self._quantity_kind, exponent),
            provenance=self._provenance.append(
                ProvenanceEntry(
                    operation="power",
                    to_unit=unit_info.canonical_name,
                    to_value=res,
                    note=f"exponent={exponent}",
                ),
                source_kind=SourceKind.DERIVED,
            ),
        )

    def __neg__(self) -> Quantity:
        return self.__mul__(-1.0)

    def _compare_pair(self, other: Quantity) -> tuple[float, float]:
        self._check_additive_operands(other, "compare")
        other_converted = other.to(self._unit)
        return self._value, other_converted._value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return False
        if self._dimension != other._dimension:
            return False
        if self._quantity_kind != other._quantity_kind:
            return False
        try:
            other_converted = other.to(self._unit)
        except UnitConversionError:
            return False
        return math.isclose(self._value, other_converted._value, rel_tol=1e-12, abs_tol=0.0)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        a, b = self._compare_pair(other)
        return a < b

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        a, b = self._compare_pair(other)
        return a <= b

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        a, b = self._compare_pair(other)
        return a > b

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        a, b = self._compare_pair(other)
        return a >= b

    def to_dict(self) -> dict[str, Any]:
        """Serialize this Quantity to an ESL schema v0.1.0 dictionary."""
        from esl.schema.contracts import EngineeringQuantitySchema

        return EngineeringQuantitySchema.from_quantity(self).model_dump(mode="json")

    def to_json(self, *, indent: int | None = None) -> str:
        """Serialize this Quantity to an ESL schema v0.1.0 JSON string."""
        from esl.schema.contracts import EngineeringQuantitySchema

        return EngineeringQuantitySchema.from_quantity(self).model_dump_json(indent=indent)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Quantity:
        """Deserialize a Quantity from an ESL schema v0.1.0 dictionary."""
        from esl.schema.contracts import EngineeringQuantitySchema

        schema_obj = EngineeringQuantitySchema.model_validate(data)
        return schema_obj.to_quantity()

    @classmethod
    def from_json(cls, raw_json: str) -> Quantity:
        """Deserialize a Quantity from an ESL schema v0.1.0 JSON string."""
        from esl.schema.contracts import EngineeringQuantitySchema

        schema_obj = EngineeringQuantitySchema.model_validate_json(raw_json)
        return schema_obj.to_quantity()

    def __repr__(self) -> str:
        kind_part = f", kind={self._quantity_kind!r}" if self._quantity_kind else ""
        return f"Quantity({self._value!r}, {self._unit!r}{kind_part})"
