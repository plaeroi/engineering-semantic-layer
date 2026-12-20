"""Local-first FastAPI application exposing bounded ESL scientific operations."""

from __future__ import annotations

import asyncio
import hmac
import math
import threading
from collections.abc import Callable, Mapping
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from esl.adapters.generic import CSVDatasetAdapter, CSVDatasetColumn, MissingValuePolicy
from esl.adapters.sdk import default_adapter_registry
from esl.aerospace.flight import (
    aerodynamic_coefficients,
    dynamic_pressure,
    isa_atmosphere,
    mach_number,
    reynolds_number,
)
from esl.boundary_conditions.contracts import BoundaryCondition, validate_boundary_condition
from esl.catalog.operations import get_operation_catalog
from esl.compatibility.engine import CompatibilityEngine
from esl.core.diagnostics import ESLError
from esl.core.dimensions import DimensionVector
from esl.core.quantity import Quantity
from esl.core.quantity_kinds import get_quantity_kind, list_quantity_kinds
from esl.datasets.contracts import EngineeringDataset
from esl.datasets.intelligence import summarize_dataset
from esl.domains import SUPPORTED_DOMAINS
from esl.interchange.envelope import EngineeringEnvelope, validate_envelope
from esl.interchange.registry import default_schema_registry
from esl.materials.models import MaterialPropertySet
from esl.math.engineering import (
    cholesky_decompose,
    integrate_samples,
    interpolate_1d,
    lu_decompose,
    qr_decompose,
    solve_linear_system,
    svd_decompose,
)
from esl.provenance.graph import ProvenanceGraph, ProvenanceGraphSchema
from esl.simulation.metadata import SimulationMetadata, validate_simulation_metadata
from esl.spatial.rotations import EulerAngles, Quaternion, RotationMatrix
from esl.spatial.tensors import EngineeringTensor, TensorSymmetry
from esl.spatial.transforms import RigidTransformation
from esl.spatial.vectors import EngineeringVector, VectorCategory
from esl.studio.schemas import (
    AerospaceISARequest,
    BuckinghamPiRequest,
    CalculusRequest,
    CovarianceValidateRequest,
    CSVImportRequest,
    DatasetAnalyzeRequest,
    LinearSolveRequest,
    MonteCarloRunRequest,
    OrientationAnalyzeRequest,
    PredefinedModelRequest,
    QuantityArithmeticRequest,
    QuantityCompareRequest,
    QuantityConvertRequest,
    SymbolicValidateRequest,
    TensorAnalyzeRequest,
    VectorTransformRequest,
)
from esl.symbolic.buckingham_pi import compute_buckingham_pi
from esl.symbolic.dimensional_analyzer import DimensionedSymbol, SymbolicDimensionAnalyzer
from esl.uncertainty.covariance import CorrelationMatrix, CovarianceMatrix
from esl.uncertainty.models import (
    DistributionSpecification,
    DistributionType,
    UncertainQuantity,
)
from esl.uncertainty.monte_carlo import InvalidSamplePolicy, propagate_monte_carlo
from esl.uncertainty.propagation import propagate_first_order
from esl.validation.rules import ValidationProfile, validate
from esl.version import (
    ESL_PHASE2_SCHEMA_VERSION,
    ESL_PHASE3_SCHEMA_VERSION,
    ESL_PHASE4_SCHEMA_VERSION,
    ESL_PHASE5_SCHEMA_VERSION,
    ESL_SCHEMA_VERSION,
    ESL_VERSION,
)

_MAX_BODY_BYTES = 2_000_000
_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'; "
    "base-uri 'self'"
)

_PREDEFINED_MODELS: dict[str, Callable[[Mapping[str, Quantity]], Quantity]] = {
    "linear_sum": lambda m: m["x1"] + m["x2"],
    "dynamic_pressure": lambda m: (0.5 * m["rho"] * (m["V"] ** 2)).as_kind("dynamic_pressure"),
    "aerodynamic_lift": lambda m: (0.5 * m["rho"] * (m["V"] ** 2) * m["S"] * m["CL"]).as_kind("lift_force"),
    "reynolds_number": lambda m: (m["rho"] * m["V"] * m["L"] / m["mu"]).as_kind("reynolds_number"),
    "nonlinear_square": lambda m: m["x"] ** 2,
    "thermal_conduction": lambda m: (m["k"] * m["dT"] / m["dx"]).as_kind("heat_flux"),
}


def _build_uncertain_inputs(
    raw_inputs: dict[str, dict[str, Any]],
) -> dict[str, UncertainQuantity]:
    out: dict[str, UncertainQuantity] = {}
    for name, spec in raw_inputs.items():
        q = Quantity(float(spec["value"]), str(spec["unit"]), kind=spec.get("kind"))
        std_val = float(spec.get("std", 0.0))
        dist: DistributionSpecification | None = None
        if spec.get("distribution_type"):
            dist = DistributionSpecification(
                distribution_type=DistributionType(spec["distribution_type"]),
                parameters={k: float(v) for k, v in spec["parameters"].items()},
                unit=str(spec.get("dist_unit", spec["unit"])),
            )
        out[name] = UncertainQuantity.create(q, std_val, distribution=dist)
    return out


def _is_valid_host_header(raw_host: str, allowed_hosts: frozenset[str]) -> bool:
    if not raw_host or any(c.isspace() for c in raw_host) or "@" in raw_host or "/" in raw_host:
        return False
    host = raw_host.strip().lower()
    if host.startswith("["):
        end_bracket = host.find("]")
        if end_bracket == -1:
            return False
        hostname = host[: end_bracket + 1]
        rest = host[end_bracket + 1 :]
        if rest:
            if not rest.startswith(":") or not rest[1:].isdigit():
                return False
            port = int(rest[1:])
            if port < 1 or port > 65535:
                return False
        return hostname in allowed_hosts
    parts = host.split(":")
    if len(parts) > 2:
        return False
    hostname = parts[0]
    if len(parts) == 2:
        if not parts[1].isdigit():
            return False
        port = int(parts[1])
        if port < 1 or port > 65535:
            return False
    return hostname in allowed_hosts


class _BoundedSecurityMiddleware:
    """Pure ASGI middleware for Host/Origin/Auth checks, bounded body ingestion, and security headers."""

    def __init__(
        self,
        app: Any,
        *,
        session_token: str | None,
        allowed_hosts: frozenset[str],
        allowed_origins: tuple[str, ...],
        max_body_bytes: int = _MAX_BODY_BYTES,
    ) -> None:
        self.app = app
        self.session_token = session_token
        self.allowed_hosts = allowed_hosts
        self.allowed_origins = frozenset(allowed_origins)
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        raw_headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
        host_vals = [v.decode("latin-1") for k, v in raw_headers if k.lower() == b"host"]
        if len(host_vals) != 1 or not _is_valid_host_header(host_vals[0], self.allowed_hosts):
            resp = JSONResponse(status_code=403, content={"detail": "Forbidden or malformed Host header."})
            await resp(scope, receive, send)
            return

        origin_vals = [v.decode("latin-1") for k, v in raw_headers if k.lower() == b"origin"]
        if len(origin_vals) > 1 or (
            len(origin_vals) == 1 and origin_vals[0] not in self.allowed_origins
        ):
            resp = JSONResponse(status_code=403, content={"detail": "Forbidden Origin header."})
            await resp(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        method = str(scope.get("method", "GET")).upper()

        if (
            self.session_token is not None
            and method != "OPTIONS"
            and path.startswith("/api/v1/")
            and path != "/api/v1/health"
        ):
            token_vals = [
                v.decode("latin-1") for k, v in raw_headers if k.lower() == b"x-esl-session-token"
            ]
            if len(token_vals) > 1:
                resp = JSONResponse(status_code=401, content={"detail": "Duplicate session token headers."})
                await resp(scope, receive, send)
                return
            provided = token_vals[0] if token_vals else ""

            cookie_tok = ""
            cookie_vals = [v.decode("latin-1") for k, v in raw_headers if k.lower() == b"cookie"]
            if cookie_vals:
                jar: SimpleCookie = SimpleCookie()
                for c_hdr in cookie_vals:
                    jar.load(c_hdr)
                if "esl_session" in jar:
                    cookie_tok = jar["esl_session"].value

            if provided and cookie_tok and not hmac.compare_digest(provided, cookie_tok):
                resp = JSONResponse(status_code=401, content={"detail": "Conflicting session credentials."})
                await resp(scope, receive, send)
                return

            valid_header = bool(provided) and hmac.compare_digest(provided, self.session_token)
            valid_cookie = bool(cookie_tok) and hmac.compare_digest(cookie_tok, self.session_token)
            if not (valid_header or valid_cookie):
                resp = JSONResponse(
                    status_code=401, content={"detail": "Invalid or missing local session token."}
                )
                await resp(scope, receive, send)
                return

        cl_vals = [v.decode("latin-1") for k, v in raw_headers if k.lower() == b"content-length"]
        if len(cl_vals) > 1:
            resp = JSONResponse(status_code=400, content={"detail": "Duplicate Content-Length header."})
            await resp(scope, receive, send)
            return
        if len(cl_vals) == 1:
            try:
                cl_int = int(cl_vals[0])
            except ValueError:
                resp = JSONResponse(status_code=400, content={"detail": "Malformed Content-Length header."})
                await resp(scope, receive, send)
                return
            if cl_int < 0:
                resp = JSONResponse(status_code=400, content={"detail": "Negative Content-Length header."})
                await resp(scope, receive, send)
                return
            if cl_int > self.max_body_bytes:
                resp = JSONResponse(
                    status_code=413, content={"detail": "Request payload exceeds 2 MB limit."}
                )
                await resp(scope, receive, send)
                return

        # Incrementally ingest request body up to max_body_bytes without buffering oversized payloads.
        buffered_messages: list[dict[str, Any]] = []
        if method in {"POST", "PUT", "PATCH"}:
            total_bytes = 0
            while True:
                message = await receive()
                msg_type = message.get("type")
                if msg_type == "http.disconnect":
                    return
                if msg_type == "http.request":
                    chunk = message.get("body", b"")
                    total_bytes += len(chunk)
                    if total_bytes > self.max_body_bytes:
                        resp = JSONResponse(
                            status_code=413,
                            content={"detail": "Request payload exceeds 2 MB limit."},
                        )
                        await resp(scope, receive, send)
                        return
                    buffered_messages.append(message)
                    if not message.get("more_body", False):
                        break
                else:
                    buffered_messages.append(message)
                    break

        msg_iter = iter(buffered_messages)

        async def _replay_receive() -> dict[str, Any]:
            try:
                return next(msg_iter)
            except StopIteration:
                return dict(await receive())

        async def _send_with_headers(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                headers: list[tuple[bytes, bytes]] = list(message.get("headers", []))
                headers.extend(
                    [
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"x-frame-options", b"DENY"),
                        (b"content-security-policy", _CSP_POLICY.encode("latin-1")),
                    ]
                )
                if path.startswith("/api/v1/"):
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, _replay_receive if buffered_messages else receive, _send_with_headers)


def create_studio_app(
    *,
    session_token: str | None = None,
    allowed_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ),
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost"),
    frontend_dist_dir: Path | None = None,
) -> FastAPI:
    """Create the local-only ESL Engineering Studio FastAPI application."""
    if session_token is not None and not session_token.strip():
        raise ValueError("session_token must be non-empty when provided.")

    compute_semaphore = threading.BoundedSemaphore(8)

    app = FastAPI(
        title="ESL Engineering Studio API",
        version=ESL_VERSION,
        docs_url=None,
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-ESL-Session-Token"],
    )
    app.add_middleware(
        _BoundedSecurityMiddleware,
        session_token=session_token,
        allowed_hosts=frozenset(h.lower() for h in allowed_hosts),
        allowed_origins=allowed_origins,
        max_body_bytes=_MAX_BODY_BYTES,
    )

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": ESL_VERSION}

    @app.get("/api/v1/capabilities")
    def capabilities() -> dict[str, Any]:
        reg = default_schema_registry()
        adapters = default_adapter_registry().list_adapters()
        return {
            "version": ESL_VERSION,
            "schema_versions": [
                ESL_SCHEMA_VERSION,
                ESL_PHASE2_SCHEMA_VERSION,
                ESL_PHASE3_SCHEMA_VERSION,
                ESL_PHASE4_SCHEMA_VERSION,
                ESL_PHASE5_SCHEMA_VERSION,
            ],
            "domains": list(SUPPORTED_DOMAINS),
            "quantity_kinds_count": len(list_quantity_kinds()),
            "validation_profiles": [p.value for p in ValidationProfile],
            "schemas_count": len(reg.list_schemas()),
            "adapters": [m.model_dump(mode="json") for m in adapters],
            "catalog_operations_count": len(get_operation_catalog()),
            "limitations": [
                "Local single-user engineering workbench; not a multi-tenant production service.",
                "Does not execute CFD, FEA, or arbitrary user-supplied Python code.",
                "Domain adapters are non-live interchange contracts.",
            ],
        }

    @app.get("/api/v1/quantities/kinds")
    def quantity_kinds(domain: str | None = None) -> list[dict[str, Any]]:
        names = list_quantity_kinds(domain=domain)
        out: list[dict[str, Any]] = []
        for name in names:
            spec = get_quantity_kind(name)
            out.append(
                {
                    "name": spec.name,
                    "display_name": spec.display_name,
                    "domain": spec.domain,
                    "default_si_unit": spec.default_si_unit,
                    "dimension": spec.dimension.to_dict(),
                    "dimension_si": spec.dimension.format_si(),
                    "is_affine": spec.is_affine,
                    "description": spec.description,
                }
            )
        return out

    @app.post("/api/v1/quantities/convert")
    def convert_quantity(req: QuantityConvertRequest) -> dict[str, Any]:
        try:
            q_orig = Quantity(req.value, req.from_unit, kind=req.kind)
            q_conv = q_orig.to(req.to_unit)
            report = validate(q_conv, profile=ValidationProfile(req.profile))
            return {
                "original": q_orig.to_dict(),
                "converted": q_conv.to_dict(),
                "dimension_si": q_conv.dimension.format_si(),
                "validation": report.model_dump(mode="json"),
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/quantities/arithmetic")
    def quantity_arithmetic(req: QuantityArithmeticRequest) -> dict[str, Any]:
        try:
            q_l = Quantity(req.left.value, req.left.unit, kind=req.left.kind)
            q_r = Quantity(req.right.value, req.right.unit, kind=req.right.kind)
            if req.operation == "add":
                res = q_l + q_r
            elif req.operation == "subtract":
                res = q_l - q_r
            elif req.operation == "multiply":
                res = q_l * q_r
            else:
                res = q_l / q_r
            return {"result": res.to_dict(), "dimension_si": res.dimension.format_si()}
        except (ESLError, ValueError, TypeError, ZeroDivisionError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/compatibility/quantities")
    def compare_quantities(req: QuantityCompareRequest) -> dict[str, Any]:
        try:
            q_l = Quantity(req.left.value, req.left.unit, kind=req.left.kind)
            q_r = Quantity(req.right.value, req.right.unit, kind=req.right.kind)
            ref_p = (
                Quantity(
                    req.reference_pressure.value,
                    req.reference_pressure.unit,
                    kind=req.reference_pressure.kind,
                )
                if req.reference_pressure is not None
                else None
            )
            rep = CompatibilityEngine().compare_quantities(
                q_l,
                q_r,
                left_frame=req.left_frame,
                right_frame=req.right_frame,
                reference_pressure=ref_p,
            )
            return rep.model_dump(mode="json")
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/spatial/vector/transform")
    def transform_vector(req: VectorTransformRequest) -> dict[str, Any]:
        try:
            vec = EngineeringVector.create(
                req.components,
                req.unit,
                reference_frame=req.source_frame,
                kind=req.kind,
                category=VectorCategory(req.category),
            )
            rot = RotationMatrix.from_axis_angle(
                req.rotation_axis, math.radians(req.rotation_angle_deg)
            )
            tf = RigidTransformation.create(
                req.source_frame,
                req.target_frame,
                rotation=rot,
                translation=req.translation,
                translation_unit=req.translation_unit,
            )
            out = tf.transform(vec)
            return {
                "original": vec.model_dump(mode="json"),
                "transformed": out.model_dump(mode="json"),
                "rotation_matrix": rot.matrix,
                "quaternion_xyzw": rot.to_quaternion().xyzw,
                "homogeneous_matrix": tf.to_homogeneous_matrix(unit=vec.unit).tolist(),
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/spatial/orientation/analyze")
    def analyze_orientation(req: OrientationAnalyzeRequest) -> dict[str, Any]:
        try:
            if req.mode == "axis_angle":
                rot = RotationMatrix.from_axis_angle(req.axis, math.radians(req.angle_deg))
                quat = rot.to_quaternion()
            elif req.mode == "quaternion":
                if req.quaternion_xyzw is None:
                    raise ValueError("quaternion_xyzw is required for mode='quaternion'.")
                quat = Quaternion(xyzw=req.quaternion_xyzw)
                rot = quat.to_rotation_matrix()
            elif req.mode == "euler":
                if req.euler_angles is None:
                    raise ValueError("euler_angles is required for mode='euler'.")
                eul_in = EulerAngles(
                    angles=req.euler_angles,
                    sequence=req.euler_sequence,
                    intrinsic=req.euler_intrinsic,
                    unit=req.euler_unit,
                )
                rot = eul_in.to_rotation_matrix()
                quat = rot.to_quaternion()
            else:
                if req.matrix is None:
                    raise ValueError("matrix is required for mode='matrix'.")
                rot = RotationMatrix(matrix=req.matrix)  # type: ignore[arg-type]
                quat = rot.to_quaternion()

            arr = rot.to_numpy()
            det = float(np.linalg.det(arr))
            ortho_res = float(np.max(np.abs(arr.T @ arr - np.eye(3))))
            euler_out = rot.to_euler(
                req.euler_sequence, intrinsic=req.euler_intrinsic, unit=req.euler_unit
            )
            q_neg = Quaternion(xyzw=(-quat.xyzw[0], -quat.xyzw[1], -quat.xyzw[2], -quat.xyzw[3]))
            return {
                "matrix": rot.matrix,
                "quaternion_xyzw": quat.xyzw,
                "negated_quaternion_xyzw": q_neg.xyzw,
                "q_and_neg_q_equivalent": quat.is_equivalent(q_neg),
                "quaternion_norm": math.sqrt(sum(c * c for c in quat.xyzw)),
                "determinant": det,
                "orthogonality_residual": ortho_res,
                "euler": euler_out.model_dump(mode="json"),
                "is_gimbal_lock": euler_out.is_gimbal_lock(),
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/spatial/tensor/analyze")
    def analyze_tensor(req: TensorAnalyzeRequest) -> dict[str, Any]:
        try:
            tensor = EngineeringTensor.create(
                req.components,
                req.unit,
                reference_frame=req.reference_frame,
                kind=req.kind,
                symmetry=TensorSymmetry(req.symmetry),
            )
            rot = RotationMatrix.from_axis_angle(
                req.rotate_axis, math.radians(req.rotate_angle_deg)
            )
            rotated = tensor.rotate(rot, target_frame=req.target_frame)
            p_vals = tensor.principal_values() if tensor.is_symmetric() else None
            i1, i2, i3 = tensor.invariants()
            return {
                "original": tensor.model_dump(mode="json"),
                "rotated": rotated.model_dump(mode="json"),
                "is_symmetric": tensor.is_symmetric(),
                "trace": tensor.trace().value,
                "principal_values": p_vals,
                "invariants": [i1.value, i2.value, i3.value],
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/materials/validate")
    def validate_material(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            mat = MaterialPropertySet.model_validate(payload)
            rep = mat.validate_consistency()
            return {"report": rep.model_dump(mode="json"), "material": mat.model_dump(mode="json")}
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/boundary-conditions/validate")
    def validate_bc(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            bc = BoundaryCondition.model_validate(payload)
            rep = validate_boundary_condition(bc)
            return rep.model_dump(mode="json")
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/uncertainty/covariance/validate")
    def validate_covariance(req: CovarianceValidateRequest) -> dict[str, Any]:
        try:
            if req.mode == "correlation":
                corr = CorrelationMatrix(variable_names=req.variable_names, matrix=req.matrix)  # type: ignore[arg-type]
                stds = req.standard_uncertainties or tuple(1.0 for _ in req.variable_names)
                cov = corr.to_covariance_matrix(stds, req.units)
            else:
                cov = CovarianceMatrix(
                    variable_names=req.variable_names,
                    units=req.units,
                    matrix=req.matrix,  # type: ignore[arg-type]
                )
                corr = cov.to_correlation_matrix()
            eigvals = [float(v) for v in np.linalg.eigvalsh(cov.to_numpy())]
            return {
                "valid": True,
                "covariance": cov.model_dump(mode="json"),
                "correlation": corr.model_dump(mode="json"),
                "standard_uncertainties": cov.standard_uncertainties(),
                "eigenvalues": eigvals,
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/uncertainty/propagate")
    def propagate_uncertainty(req: PredefinedModelRequest) -> dict[str, Any]:
        try:
            inputs = _build_uncertain_inputs(req.inputs)
            cov: CovarianceMatrix | None = None
            if req.correlation_matrix is not None:
                names = tuple(inputs.keys())
                corr = CorrelationMatrix(variable_names=names, matrix=req.correlation_matrix)  # type: ignore[arg-type]
                stds = tuple(inputs[n].standard_uncertainty.value for n in names)
                units = tuple(inputs[n].nominal_quantity().unit for n in names)
                cov = corr.to_covariance_matrix(stds, units)
            res = propagate_first_order(
                inputs,
                _PREDEFINED_MODELS[req.model_id],
                covariance=cov,
                output_name=req.model_id,
            )
            return res.model_dump(mode="json")
        except (ESLError, ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/uncertainty/monte-carlo")
    async def run_monte_carlo(req: MonteCarloRunRequest) -> dict[str, Any]:
        if not compute_semaphore.acquire(blocking=False):
            raise HTTPException(status_code=429, detail="Concurrent computation limit reached.")

        def _execute_mc() -> dict[str, Any]:
            try:
                inputs = _build_uncertain_inputs(req.inputs)
                res = propagate_monte_carlo(
                    inputs,
                    _PREDEFINED_MODELS[req.model_id],
                    num_samples=req.num_samples,
                    seed=req.seed,
                    invalid_policy=InvalidSamplePolicy.RECORD_AND_EXCLUDE,
                    output_name=req.model_id,
                    max_samples=50_000,
                )
                return res.model_dump(mode="json")
            finally:
                compute_semaphore.release()

        try:
            return await asyncio.shield(asyncio.to_thread(_execute_mc))
        except (ESLError, ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/symbolic/validate")
    def validate_symbolic(req: SymbolicValidateRequest) -> dict[str, Any]:
        try:
            syms = {
                k: DimensionedSymbol.create(k, DimensionVector.from_mapping(v))
                for k, v in req.symbols.items()
            }
            rep = SymbolicDimensionAnalyzer().validate_equation(req.equation, syms)
            return rep.model_dump(mode="json")
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/symbolic/buckingham-pi")
    def buckingham_pi(req: BuckinghamPiRequest) -> dict[str, Any]:
        try:
            syms = [
                DimensionedSymbol.create(
                    str(v["symbol"]),
                    DimensionVector.from_mapping(v["dimension"]),
                )
                for v in req.variables
            ]
            rep = compute_buckingham_pi(syms, repeating_variables=req.repeating_variables)
            return rep.model_dump(mode="json")
        except (ESLError, ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/simulation/validate")
    def validate_simulation(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            sim = SimulationMetadata.model_validate(payload)
            return validate_simulation_metadata(sim).model_dump(mode="json")
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/provenance/inspect")
    def inspect_provenance(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            schema = ProvenanceGraphSchema.model_validate(payload)
            graph = ProvenanceGraph.from_schema(schema)
            ancestors_map = {n.node_id: list(graph.ancestors(n.node_id)) for n in schema.nodes}
            return {"graph": schema.model_dump(mode="json"), "ancestors": ancestors_map}
        except (ESLError, ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/schemas")
    def list_schemas() -> list[dict[str, str]]:
        reg = default_schema_registry()
        return [{"schema_id": sid, "version": ver} for sid, ver in reg.list_schemas()]

    @app.get("/api/v1/schemas/{schema_id}/{version}")
    def get_schema(schema_id: str, version: str) -> dict[str, Any]:
        try:
            return default_schema_registry().export_json_schema(schema_id, version)
        except ESLError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/interchange/csv-import")
    def import_csv(req: CSVImportRequest) -> dict[str, Any]:
        try:
            cols = [CSVDatasetColumn.model_validate(c) for c in req.columns]
            res = CSVDatasetAdapter().import_csv(
                req.raw_csv,
                dataset_id_prefix=req.dataset_id_prefix,
                columns=cols,
                missing_policy=MissingValuePolicy(req.missing_policy),
            )
            return {
                "success": res.success,
                "datasets": [d.model_dump(mode="json") for d in (res.data or ())],
                "issues": [i.model_dump(mode="json") for i in res.issues],
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/interchange/validate-envelope")
    def validate_interchange_envelope(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            env = EngineeringEnvelope.model_validate(payload)
            return validate_envelope(env).model_dump(mode="json")
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/math/linear-solve")
    def math_linear_solve(req: LinearSolveRequest) -> dict[str, Any]:
        try:
            solve_res = solve_linear_system(req.matrix, req.rhs)
            decomp_fn = {
                "lu": lu_decompose,
                "qr": qr_decompose,
                "svd": svd_decompose,
                "cholesky": cholesky_decompose,
            }[req.decomposition]
            decomp_res = decomp_fn(req.matrix)
            return {
                "solve": solve_res.model_dump(mode="json"),
                "decomposition": decomp_res.model_dump(mode="json"),
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/math/calculus")
    def math_calculus(req: CalculusRequest) -> dict[str, Any]:
        try:
            integ = integrate_samples(req.x, req.y, method=req.integral_method)
            interp = (
                interpolate_1d(req.x, req.y, req.x_query, method=req.interp_method).model_dump(
                    mode="json"
                )
                if req.x_query is not None
                else None
            )
            return {"integration": integ.model_dump(mode="json"), "interpolation": interp}
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/aerospace/isa")
    def aerospace_isa(req: AerospaceISARequest) -> dict[str, Any]:
        try:
            alt_q = Quantity(req.altitude, req.altitude_unit, kind="length")
            vel_q = Quantity(req.velocity, req.velocity_unit, kind="flight_velocity")
            len_q = Quantity(req.ref_length, req.ref_length_unit, kind="length")
            area_q = Quantity(req.ref_area, req.ref_area_unit, kind="area")
            isa = isa_atmosphere(alt_q)
            rho_q = Quantity(isa.density_kg_m3, "kg/m^3", kind="density")
            a_q = Quantity(isa.speed_of_sound_m_s, "m/s", kind="speed_of_sound")
            mu_q = Quantity(isa.dynamic_viscosity_pa_s, "Pa*s", kind="dynamic_viscosity")
            m_q = mach_number(vel_q, a_q)
            q_inf = dynamic_pressure(rho_q, vel_q)
            re_q = reynolds_number(rho_q, vel_q, len_q, mu_q)
            coeffs = (
                aerodynamic_coefficients(
                    q_inf=q_inf,
                    ref_area=area_q,
                    lift=(
                        Quantity(req.lift, req.force_unit, kind="lift_force")
                        if req.lift is not None
                        else None
                    ),
                    drag=(
                        Quantity(req.drag, req.force_unit, kind="drag_force")
                        if req.drag is not None
                        else None
                    ),
                ).model_dump(mode="json")
                if (req.lift is not None or req.drag is not None)
                else None
            )
            profile = [
                isa_atmosphere(Quantity(float(h), "m", kind="length")).model_dump(mode="json")
                for h in range(0, 22_000, 2_000)
            ]
            return {
                "atmosphere": isa.model_dump(mode="json"),
                "mach": m_q.value,
                "dynamic_pressure_pa": q_inf.value,
                "reynolds_number": re_q.value,
                "coefficients": coeffs,
                "profile": profile,
            }
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/datasets/analyze")
    def analyze_datasets(req: DatasetAnalyzeRequest) -> dict[str, Any]:
        try:
            ds_objs = [EngineeringDataset.model_validate(d) for d in req.datasets]
            return summarize_dataset(ds_objs, iqr_factor=req.iqr_factor).model_dump(mode="json")
        except (ESLError, ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if frontend_dist_dir is not None and (frontend_dist_dir / "index.html").is_file():
        assets_dir = frontend_dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="studio-assets")

        @app.get("/", include_in_schema=False)
        def serve_studio_index() -> FileResponse:
            resp = FileResponse(frontend_dist_dir / "index.html")
            if session_token is not None:
                resp.set_cookie(
                    key="esl_session",
                    value=session_token,
                    httponly=True,
                    samesite="strict",
                    path="/api/v1",
                )
            return resp

    return app
