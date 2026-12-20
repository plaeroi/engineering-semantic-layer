"""Generic JSON, CSV, and Numerical Array dataset adapters."""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from esl.adapters.sdk import AdapterCapability, AdapterManifest, AdapterResult
from esl.core.diagnostics import Severity, ValidationIssue
from esl.core.dimensions import DimensionVector
from esl.core.quantity import Quantity
from esl.core.units import parse_unit
from esl.datasets.contracts import EngineeringDataset
from esl.interchange.envelope import EngineeringEnvelope, validate_envelope
from esl.provenance.records import Provenance, SourceKind


def _escape_csv_cell(text: str) -> str:
    """Prevent spreadsheet formula injection on exported text fields."""
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


class JSONInterchangeAdapter:
    """Adapter for validating and importing/exporting EngineeringEnvelope JSON documents."""

    manifest = AdapterManifest(
        adapter_id="esl.generic.json",
        application_name="JSON Interchange",
        supported_versions=("0.5.0",),
        supported_contracts=("engineering_envelope",),
        import_formats=("json",),
        export_formats=("json",),
        capabilities=(AdapterCapability.IMPORT, AdapterCapability.EXPORT, AdapterCapability.VALIDATE),
        assumptions=("Payload conforms to a registered ESL schema version.",),
        limitations=("Does not execute embedded callables or external URLs.",),
        is_live_integration=False,
    )

    def import_json(self, raw_json: str) -> AdapterResult:
        try:
            env = EngineeringEnvelope.model_validate_json(raw_json)
            rep = validate_envelope(env)
            return AdapterResult(success=rep.is_valid, data=env, issues=rep.issues)
        except Exception as exc:
            return AdapterResult(
                success=False,
                issues=(ValidationIssue(code="adapter.json_import_error", severity=Severity.ERROR, message=str(exc)),),
            )

    def export_json(self, envelope: EngineeringEnvelope) -> str:
        return envelope.model_dump_json(indent=2)

    def validate_data(self, data: Any) -> AdapterResult:
        if isinstance(data, str):
            return self.import_json(data)
        if isinstance(data, EngineeringEnvelope):
            rep = validate_envelope(data)
            return AdapterResult(success=rep.is_valid, data=data, issues=rep.issues)
        return AdapterResult(
            success=False,
            issues=(
                ValidationIssue(
                    code="adapter.invalid_input_type",
                    severity=Severity.ERROR,
                    message="Expected JSON string or EngineeringEnvelope.",
                ),
            ),
        )


class MissingValuePolicy(StrEnum):
    """Policy for empty cells when importing CSV engineering datasets."""

    REJECT = "reject"
    SKIP_ROW = "skip_row"


class CSVDatasetColumn(BaseModel):
    """Explicit column-to-quantity mapping requiring unit and quantity_kind."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    column_name: str
    field_name: str
    unit: str
    quantity_kind: str


class CSVDatasetAdapter:
    """Adapter for importing/exporting CSV rows into EngineeringDataset with explicit units."""

    manifest = AdapterManifest(
        adapter_id="esl.generic.csv",
        application_name="CSV Tabular Data",
        supported_versions=("1.0",),
        supported_contracts=("engineering_dataset",),
        import_formats=("csv",),
        export_formats=("csv",),
        capabilities=(AdapterCapability.IMPORT, AdapterCapability.EXPORT, AdapterCapability.VALIDATE),
        assumptions=("Caller provides explicit CSVDatasetColumn mappings with units and quantity kinds.",),
        limitations=("Never infers units from column headers or converts malformed strings to zero.",),
        is_live_integration=False,
    )

    def import_csv(
        self,
        raw_csv: str,
        *,
        dataset_id_prefix: str,
        columns: Sequence[CSVDatasetColumn],
        missing_policy: MissingValuePolicy = MissingValuePolicy.REJECT,
    ) -> AdapterResult:
        if not columns:
            return AdapterResult(
                success=False,
                issues=(
                    ValidationIssue(
                        code="adapter.csv_no_columns",
                        severity=Severity.ERROR,
                        message="Explicit CSVDatasetColumn definitions are required.",
                    ),
                ),
            )
        reader = csv.DictReader(io.StringIO(raw_csv, newline=""))
        try:
            fieldnames = reader.fieldnames
            if fieldnames is None:
                return AdapterResult(
                    success=False,
                    issues=(
                        ValidationIssue(
                            code="adapter.csv_empty",
                            severity=Severity.ERROR,
                            message="CSV input has no header row.",
                        ),
                    ),
                )
            if len(set(fieldnames)) != len(fieldnames):
                return AdapterResult(
                    success=False,
                    issues=(
                        ValidationIssue(
                            code="adapter.csv_duplicate_columns",
                            severity=Severity.ERROR,
                            message="CSV header contains duplicate column names.",
                        ),
                    ),
                )
            missing_cols = [c.column_name for c in columns if c.column_name not in fieldnames]
            if missing_cols:
                return AdapterResult(
                    success=False,
                    issues=(
                        ValidationIssue(
                            code="adapter.csv_missing_columns",
                            severity=Severity.ERROR,
                            message=f"CSV is missing required columns: {missing_cols}.",
                        ),
                    ),
                )

            datasets: list[EngineeringDataset] = []
            issues: list[ValidationIssue] = []

            rows_iter = list(enumerate(reader, start=1))
        except csv.Error as exc:
            return AdapterResult(
                success=False,
                issues=(
                    ValidationIssue(
                        code="adapter.csv_parse_error",
                        severity=Severity.ERROR,
                        message=f"Malformed CSV input: {exc}",
                    ),
                ),
            )

        for row_idx, row in rows_iter:
            fields: dict[str, Quantity] = {}
            skip = False
            for col in columns:
                raw_val = (row.get(col.column_name) or "").strip()
                if raw_val == "":
                    if missing_policy == MissingValuePolicy.REJECT:
                        issues.append(
                            ValidationIssue(
                                code="adapter.csv_missing_value",
                                severity=Severity.ERROR,
                                message=f"Row {row_idx} column '{col.column_name}' is empty.",
                            )
                        )
                        return AdapterResult(success=False, issues=tuple(issues))
                    skip = True
                    break
                try:
                    num = float(raw_val)
                    if not math.isfinite(num):
                        raise ValueError("Non-finite float")
                    fields[col.field_name] = Quantity(
                        num,
                        col.unit,
                        kind=col.quantity_kind,
                        provenance=Provenance(source_kind=SourceKind.USER_INPUT, source_app="csv_adapter"),
                    )
                except Exception as exc:
                    issues.append(
                        ValidationIssue(
                            code="adapter.csv_malformed_value",
                            severity=Severity.ERROR,
                            message=f"Row {row_idx} column '{col.column_name}' invalid value '{raw_val}': {exc}",
                        )
                    )
                    return AdapterResult(success=False, issues=tuple(issues))
            if not skip:
                datasets.append(
                    EngineeringDataset.from_quantities(
                        dataset_id=f"{dataset_id_prefix}-row-{row_idx}",
                        fields=fields,
                    )
                )

        return AdapterResult(success=True, data=tuple(datasets), issues=tuple(issues))

    def export_csv(self, datasets: Sequence[EngineeringDataset]) -> str:
        if not datasets:
            return ""
        field_names = list(datasets[0].fields.keys())
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["dataset_id", *[_escape_csv_cell(f) for f in field_names]])
        for ds in datasets:
            row = [_escape_csv_cell(ds.dataset_id)]
            for fname in field_names:
                q = ds.fields[fname]
                row.append(str(q.value))
            writer.writerow(row)
        return buf.getvalue()

    def validate_data(self, data: Any) -> AdapterResult:
        if isinstance(data, tuple) and all(isinstance(d, EngineeringDataset) for d in data):
            return AdapterResult(success=True, data=data)
        return AdapterResult(
            success=False,
            issues=(
                ValidationIssue(
                    code="adapter.csv_invalid_data",
                    severity=Severity.ERROR,
                    message="Use import_csv() with explicit CSVDatasetColumn definitions.",
                ),
            ),
        )


class NumericalArrayField(BaseModel):
    """Explicit unit- and dimension-annotated 1D/ND numerical array field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    field_id: str
    values: tuple[float, ...]
    unit: str
    dimension: dict[str, str]
    quantity_kind: str | None = None
    shape: tuple[int, ...]

    @field_validator("values")
    @classmethod
    def _validate_finite(cls, v: tuple[float, ...]) -> tuple[float, ...]:
        if any(not math.isfinite(x) for x in v):
            raise ValueError("NumericalArrayField values must be finite.")
        return v

    @model_validator(mode="after")
    def _validate_shape_and_unit(self) -> NumericalArrayField:
        expected = 1
        for dim_len in self.shape:
            if dim_len <= 0:
                raise ValueError("Shape dimensions must be positive.")
            expected *= dim_len
        if len(self.values) != expected:
            raise ValueError(f"Expected {expected} values for shape {self.shape}, got {len(self.values)}.")
        u_info = parse_unit(self.unit)
        if DimensionVector.from_mapping(self.dimension) != u_info.dimension:
            raise ValueError("Declared dimension does not match unit.")
        return self


class NumericalDatasetAdapter:
    """Adapter for validating structured numerical array fields without pandas."""

    manifest = AdapterManifest(
        adapter_id="esl.generic.numerical_array",
        application_name="Numerical Array Dataset",
        supported_versions=("1.0",),
        supported_contracts=("numerical_array_field",),
        import_formats=("json", "python"),
        export_formats=("json",),
        capabilities=(AdapterCapability.IMPORT, AdapterCapability.VALIDATE),
        assumptions=("Flattened row-major array values match declared shape.",),
        limitations=("Max 1,000,000 elements per field in v0.5.0.",),
        is_live_integration=False,
    )

    def validate_data(self, data: Any) -> AdapterResult:
        try:
            field = (
                data
                if isinstance(data, NumericalArrayField)
                else NumericalArrayField.model_validate(data)
            )
            if len(field.values) > 1_000_000:
                raise ValueError("Array exceeds 1,000,000 element limit.")
            return AdapterResult(success=True, data=field)
        except Exception as exc:
            return AdapterResult(
                success=False,
                issues=(ValidationIssue(code="adapter.array_invalid", severity=Severity.ERROR, message=str(exc)),),
            )
