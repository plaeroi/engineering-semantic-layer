"""Phase 6 backend API tests verifying security, limits, and scientific parity with ESL core."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from esl import Quantity
from esl.studio.app import create_studio_app


def test_studio_api_auth_and_health() -> None:
    app = create_studio_app(session_token="secret-local-token")
    client = TestClient(app, base_url="http://127.0.0.1")

    # Test-only host 'testserver' is rejected by default
    assert client.get("/api/v1/health", headers={"Host": "testserver"}).status_code == 403

    # Health is accessible without token
    r_health = client.get("/api/v1/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    # Protected routes reject missing/invalid token
    assert client.get("/api/v1/capabilities").status_code == 401
    assert (
        client.get(
            "/api/v1/capabilities", headers={"X-ESL-Session-Token": "wrong"}
        ).status_code
        == 401
    )

    r_cap = client.get(
        "/api/v1/capabilities", headers={"X-ESL-Session-Token": "secret-local-token"}
    )
    assert r_cap.status_code == 200
    assert r_cap.json()["quantity_kinds_count"] == 79


def test_studio_api_reference_workflows_match_esl_core() -> None:
    client = TestClient(create_studio_app(session_token=None), base_url="http://127.0.0.1")

    # 1. Convert 3530 mm -> 3.53 m
    r_conv = client.post(
        "/api/v1/quantities/convert",
        json={"value": 3530.0, "from_unit": "mm", "to_unit": "m", "kind": "length"},
    )
    assert r_conv.status_code == 200
    assert math.isclose(r_conv.json()["converted"]["value"], Quantity(3530.0, "mm", kind="length").to("m").value, rel_tol=1e-12)

    # 2. Reject torque + energy arithmetic
    r_arith = client.post(
        "/api/v1/quantities/arithmetic",
        json={
            "left": {"value": 100.0, "unit": "N*m", "kind": "torque"},
            "right": {"value": 100.0, "unit": "J", "kind": "energy"},
            "operation": "add",
        },
    )
    assert r_arith.status_code == 400

    # 3. Rotate (1,0,0) by +90 deg around Z -> (0,1,0)
    r_vec = client.post(
        "/api/v1/spatial/vector/transform",
        json={
            "components": [1.0, 0.0, 0.0],
            "unit": "m",
            "kind": "length",
            "category": "free_vector",
            "rotation_axis": [0.0, 0.0, 1.0],
            "rotation_angle_deg": 90.0,
        },
    )
    assert r_vec.status_code == 200
    out_c = r_vec.json()["transformed"]["components"]
    assert math.isclose(out_c[0], 0.0, abs_tol=1e-12)
    assert math.isclose(out_c[1], 1.0, rel_tol=1e-12)

    # 4. Aerospace lift uncertainty: 12250 N, u = 980 N
    r_lift = client.post(
        "/api/v1/uncertainty/propagate",
        json={
            "model_id": "aerodynamic_lift",
            "inputs": {
                "rho": {"value": 1.225, "unit": "kg/m^3", "kind": "density", "std": 0.0},
                "V": {"value": 50.0, "unit": "m/s", "kind": "flight_velocity", "std": 2.0},
                "S": {"value": 10.0, "unit": "m^2", "kind": "area", "std": 0.0},
                "CL": {"value": 0.8, "unit": "dimensionless", "kind": "lift_coefficient", "std": 0.0},
            },
        },
    )
    assert r_lift.status_code == 200
    assert math.isclose(r_lift.json()["output"]["nominal"]["value"], 12250.0, rel_tol=1e-12)
    assert math.isclose(r_lift.json()["output"]["standard_uncertainty"]["value"], 980.0, rel_tol=1e-6)

    # 5. Buckingham Pi Reynolds group
    r_pi = client.post(
        "/api/v1/symbolic/buckingham-pi",
        json={
            "variables": [
                {"symbol": "rho", "dimension": {"M": "1", "L": "-3"}},
                {"symbol": "V", "dimension": {"L": "1", "T": "-1"}},
                {"symbol": "L", "dimension": {"L": "1"}},
                {"symbol": "mu", "dimension": {"M": "1", "L": "-1", "T": "-1"}},
            ],
            "repeating_variables": ["rho", "V", "L"],
        },
    )
    assert r_pi.status_code == 200
    assert r_pi.json()["null_space_dimension"] == 1
    assert r_pi.json()["pi_groups"][0]["is_dimensionless"] is True

    # 6. Invalid covariance rejected
    r_cov = client.post(
        "/api/v1/uncertainty/covariance/validate",
        json={
            "mode": "covariance",
            "variable_names": ["a", "b"],
            "units": ["m", "m"],
            "matrix": [[1.0, 2.0], [2.0, 1.0]],
        },
    )
    assert r_cov.status_code == 400


def test_studio_api_security_host_origin_size_and_symbolic_bounds() -> None:
    client = TestClient(create_studio_app(session_token="tok"), base_url="http://127.0.0.1")
    headers = {"X-ESL-Session-Token": "tok"}

    # Forbidden Host header (DNS rebinding guard)
    r_host = client.get("/api/v1/capabilities", headers={**headers, "Host": "evil.example.com"})
    assert r_host.status_code == 403

    # Forbidden Origin header
    r_orig = client.get(
        "/api/v1/capabilities", headers={**headers, "Origin": "https://evil.example.com"}
    )
    assert r_orig.status_code == 403

    # Oversized body without relying solely on Content-Length (> 2 MB)
    huge_payload = '{"equation": "' + ("x" * 2_050_000) + '", "symbols": {}}'
    r_big = client.post(
        "/api/v1/symbolic/validate",
        content=huge_payload,
        headers={**headers, "Content-Type": "application/json"},
    )
    assert r_big.status_code == 413

    # Symbolic exponent magnitude limit (|exp| > 1000 rejected)
    r_exp = client.post(
        "/api/v1/symbolic/validate",
        json={"equation": "x ** 5000", "symbols": {"x": {"L": "1"}}},
        headers=headers,
    )
    assert r_exp.status_code == 200
    assert r_exp.json()["is_dimensionally_consistent"] is False

    # Symbolic character length limit (> 1000 rejected)
    r_len = client.post(
        "/api/v1/symbolic/validate",
        json={"equation": "x" + (" + x" * 300), "symbols": {"x": {"L": "1"}}},
        headers=headers,
    )
    assert r_len.status_code == 422


def test_studio_api_serves_production_dist_with_httponly_cookie(tmp_path) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html><body>ESL Studio</body></html>", encoding="utf-8")

    app = create_studio_app(session_token="cookie-secret", frontend_dist_dir=dist_dir)
    client = TestClient(app, base_url="http://127.0.0.1")

    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "ESL Studio" in r_root.text
    set_cookie = r_root.headers.get("set-cookie", "")
    assert "esl_session=" in set_cookie
    assert "HttpOnly" in set_cookie

    # Subsequent API call using cookie succeeds without header
    r_cap = client.get("/api/v1/capabilities")
    assert r_cap.status_code == 200
