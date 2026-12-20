"""Strict Pydantic request/response contracts for the local Studio API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _no_bool(v: Any) -> Any:
    if isinstance(v, bool):
        raise ValueError("Boolean is not permitted for a numeric field.")
    return v


class QuantityConvertRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float = Field(allow_inf_nan=False)
    from_unit: str
    to_unit: str
    kind: str | None = None
    profile: str = "general"

    @field_validator("value", mode="before")
    @classmethod
    def _check_val(cls, v: Any) -> Any:
        return _no_bool(v)


class QuantityInputDTO(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float = Field(allow_inf_nan=False)
    unit: str
    kind: str | None = None

    @field_validator("value", mode="before")
    @classmethod
    def _check_val(cls, v: Any) -> Any:
        return _no_bool(v)


class QuantityArithmeticRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    left: QuantityInputDTO
    right: QuantityInputDTO
    operation: Literal["add", "subtract", "multiply", "divide"]


class QuantityCompareRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    left: QuantityInputDTO
    right: QuantityInputDTO
    left_frame: str | None = None
    right_frame: str | None = None
    reference_pressure: QuantityInputDTO | None = None


class VectorTransformRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    components: tuple[float, float, float]
    unit: str
    kind: str | None = None
    category: Literal[
        "spatial_point", "free_vector", "displacement", "direction", "polar", "axial"
    ] = "spatial_point"
    source_frame: str = "body"
    target_frame: str = "global"
    rotation_axis: tuple[float, float, float] = (0.0, 0.0, 1.0)
    rotation_angle_deg: float = Field(default=0.0, allow_inf_nan=False)
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    translation_unit: str = "meter"


class OrientationAnalyzeRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: Literal["axis_angle", "quaternion", "euler", "matrix"]
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)
    angle_deg: float = Field(default=0.0, allow_inf_nan=False)
    quaternion_xyzw: tuple[float, float, float, float] | None = None
    euler_angles: tuple[float, float, float] | None = None
    euler_sequence: str = "ZYX"
    euler_intrinsic: bool = True
    euler_unit: Literal["rad", "deg"] = "deg"
    matrix: list[list[float]] | None = None


class TensorAnalyzeRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    components: list[list[float]]
    unit: str = "MPa"
    kind: str | None = "normal_stress"
    reference_frame: str = "body"
    symmetry: Literal["general", "symmetric", "diagonal"] = "symmetric"
    rotate_axis: tuple[float, float, float] = (0.0, 0.0, 1.0)
    rotate_angle_deg: float = Field(default=0.0, allow_inf_nan=False)
    target_frame: str = "global"


class CovarianceValidateRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: Literal["covariance", "correlation"] = "covariance"
    variable_names: tuple[str, ...]
    units: tuple[str, ...]
    standard_uncertainties: tuple[float, ...] | None = None
    matrix: list[list[float]]


class PredefinedModelRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: Literal[
        "linear_sum",
        "dynamic_pressure",
        "aerodynamic_lift",
        "reynolds_number",
        "nonlinear_square",
        "thermal_conduction",
    ]
    inputs: dict[str, dict[str, Any]]
    correlation_matrix: list[list[float]] | None = None


class MonteCarloRunRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: Literal[
        "linear_sum",
        "dynamic_pressure",
        "aerodynamic_lift",
        "reynolds_number",
        "nonlinear_square",
        "thermal_conduction",
    ]
    inputs: dict[str, dict[str, Any]]
    num_samples: int = Field(default=2000, ge=10, le=50_000)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)


class SymbolicValidateRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    equation: str = Field(min_length=1, max_length=1000)
    symbols: dict[str, dict[str, str]]

    @field_validator("symbols")
    @classmethod
    def _check_symbol_count(cls, v: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        if len(v) > 64:
            raise ValueError("At most 64 symbols are allowed per request.")
        return v


class BuckinghamPiRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    variables: list[dict[str, Any]] = Field(min_length=1, max_length=16)
    repeating_variables: list[str] | None = None


class CSVImportRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    raw_csv: str = Field(max_length=500_000)
    dataset_id_prefix: str = "imported"
    columns: list[dict[str, str]]
    missing_policy: Literal["reject", "skip_row"] = "reject"


class LinearSolveRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    matrix: list[list[float]] = Field(min_length=1, max_length=64)
    rhs: list[float] = Field(min_length=1, max_length=64)
    decomposition: Literal["lu", "qr", "svd", "cholesky"] = "lu"


class CalculusRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    x: list[float] = Field(min_length=2, max_length=2000)
    y: list[float] = Field(min_length=2, max_length=2000)
    x_query: list[float] | None = Field(default=None, max_length=500)
    interp_method: Literal["linear", "cubic"] = "linear"
    integral_method: Literal["trapezoid", "simpson"] = "trapezoid"


class AerospaceISARequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    altitude: float = Field(allow_inf_nan=False)
    altitude_unit: str = "m"
    velocity: float = Field(default=250.0, allow_inf_nan=False)
    velocity_unit: str = "m/s"
    ref_length: float = Field(default=1.0, allow_inf_nan=False)
    ref_length_unit: str = "m"
    ref_area: float = Field(default=10.0, allow_inf_nan=False)
    ref_area_unit: str = "m^2"
    lift: float | None = Field(default=None, allow_inf_nan=False)
    drag: float | None = Field(default=None, allow_inf_nan=False)
    force_unit: str = "N"


class DatasetAnalyzeRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    datasets: list[dict[str, Any]] = Field(min_length=1, max_length=1000)
    iqr_factor: float = Field(default=1.5, gt=0.0, allow_inf_nan=False)
