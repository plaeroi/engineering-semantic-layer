"""JSON serialization and schema validation tests."""

from __future__ import annotations

import json
import math

import pytest

from esl import (
    ESL_SCHEMA_VERSION,
    Provenance,
    Quantity,
    SchemaValidationError,
    SourceKind,
    export_quantity_json_schema,
)


def test_quantity_json_roundtrip_preserves_semantics_and_provenance() -> None:
    original = Quantity(
        3530.0,
        "mm",
        kind="length",
        provenance=Provenance(source_kind=SourceKind.MEASUREMENT, source_app="CAD"),
        validate=True,
    ).to("m")

    raw_json = original.to_json(indent=2)
    parsed_payload = json.loads(raw_json)
    assert parsed_payload["schema_version"] == ESL_SCHEMA_VERSION

    restored = Quantity.from_json(raw_json)
    assert math.isclose(restored.value, original.value, rel_tol=1e-12)
    assert restored.unit == original.unit
    assert restored.dimension == original.dimension
    assert restored.quantity_kind == original.quantity_kind
    assert restored.validation_status == original.validation_status
    assert restored.provenance == original.provenance


def test_tampered_dimension_rejected_on_deserialization() -> None:
    q = Quantity(10.0, "m", kind="length")
    payload = q.to_dict()
    payload["dimension"]["M"] = "1"  # Inconsistent with 'meter'

    with pytest.raises(SchemaValidationError):
        Quantity.from_dict(payload)


def test_json_schema_export_structure() -> None:
    schema = export_quantity_json_schema()
    assert schema["title"] == "EngineeringQuantitySchema"
    assert "value" in schema["properties"]
    assert "provenance" in schema["properties"]
    assert schema.get("additionalProperties") is False


def test_schema_rejects_extra_fields_bool_and_provenance_nan() -> None:
    from pydantic import ValidationError

    base = Quantity(10.0, "m", kind="length").to_dict()

    with_extra = dict(base)
    with_extra["unexpected_field"] = "bad"
    with pytest.raises(ValidationError):
        Quantity.from_dict(with_extra)

    with_bool = dict(base)
    with_bool["value"] = True
    with pytest.raises(ValidationError):
        Quantity.from_dict(with_bool)

    with_bad_ver = dict(base)
    with_bad_ver["schema_version"] = "0.2.0"
    with pytest.raises(ValidationError):
        Quantity.from_dict(with_bad_ver)

    with_prov_nan = Quantity(10.0, "m", kind="length").to_dict()
    with_prov_nan["provenance"]["original_value"] = float("nan")
    with pytest.raises(ValidationError):
        Quantity.from_dict(with_prov_nan)

    with_entry_inf = Quantity(10.0, "m", kind="length").to_dict()
    with_entry_inf["provenance"]["history"][0]["to_value"] = float("inf")
    with pytest.raises(ValidationError):
        Quantity.from_dict(with_entry_inf)
