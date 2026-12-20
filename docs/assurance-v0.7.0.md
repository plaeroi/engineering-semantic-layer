# Engineering Semantic Layer v0.7.0 — Scientific & Security Assurance Documentation

## 1. Authoritative Reference Frameworks

- **BIPM SI Brochure (9th edition):** 7 SI base dimensions (`M`, `L`, `T`, `I`, `Theta`, `N`, `J`) and exact defining constants.
- **NIST SP 811:** Exact conversion factors (`1 in = 0.0254 m`, `1 ft = 0.3048 m`, `1 lbm = 0.45359237 kg`, `1 atm = 101325 Pa`, `1 knot = 1852/3600 m/s`).
- **JCGM 100 (GUM):** First-order Taylor-series propagation `u^2(y) = J Sigma J^T` and differential temperature uncertainty.
- **JCGM 101:** Monte Carlo propagation with explicit distribution specifications, seeded local RNG (`PCG64`), and empirical coverage quantiles `[0.025, 0.975]`.
- **IEEE 754:** Binary64 floating-point arithmetic, finite-value enforcement (`NaN`/`±inf` rejection), and scale-aware tolerances.
- **OWASP ASVS / CWE:** Loopback binding, Host/Origin DNS-rebinding defense, `HttpOnly; SameSite=Strict` session tokens, incremental ASGI body bounds, and AST-only symbolic evaluation.

> ESL does not claim formal regulatory certification or accreditation.

## 2. Numerical Tolerance Policy

ESL avoids applying a single global epsilon across all domains:

| Domain | Quantity / Check | Policy / Tolerance | Rationale |
|---|---|---|---|
| Dimensional Exponents | SI base powers | Exact `fractions.Fraction` | Exact rational algebra; unit-scale independent |
| Rotations (`SO(3)`) | `det(R) = +1`, `R^T R = I`, `\|q\| = 1` | `abs_tol = 1e-9` | Dimensionless unit-scale geometric invariants |
| Frame Graph Cycles | Rotation & translation agreement | `rot_atol = 1e-7`, `trans_atol = 1e-7` | Accommodates multi-hop composition rounding |
| Covariance & Tensors | Symmetry & PSD (`lambda_min`) | Scale-aware `1e-9 * max_abs` / `-1e-10 * max_abs` (exact `0` if `max_abs == 0`) | Prevents small-magnitude (`1e-12`) matrices from bypassing checks and ensures unit-conversion invariance |
| Material Consistency | Isotropic `G`, `K` vs `E`, `nu` | `rel_tol = 1e-4` (configurable) | Empirical constitutive property tolerances |
| Monte Carlo Statistics | Analytical `E[Y]`, `Var[Y]` benchmarks | Sample-count justified (`rel_tol = 0.03–0.06` at `N = 40,000`) | Accounts for finite-sample Monte Carlo standard error |

## 3. Confirmed Findings & Corrective Actions (v0.7.0)

| ID | Module | Defect / Limitation | Correction |
|---|---|---|---|
| `SEC-01` | `esl.studio.app` | `testserver` accepted in default `_ALLOWED_HOSTS`; missing/malformed `Host` bypassed | Default `allowed_hosts=("127.0.0.1", "localhost")`, strict Host parser, 403 on `testserver`/malformed Host |
| `SEC-02` | `esl.studio.app` | `await request.body()` buffered entire stream before 2 MB check; malformed `Content-Length` raised 500 | Pure ASGI `_BoundedSecurityMiddleware` with `Content-Length` validation and incremental chunk counting |
| `SEC-03` | `esl.studio.app` | `run_monte_carlo` blocked event loop and could release semaphore on client disconnect | Offloaded to `asyncio.to_thread` with `asyncio.shield` and `threading.BoundedSemaphore(8)` released in worker `finally` |
| `SEC-04` | `esl.studio.app` | Missing browser security headers & `import_csv` unhandled errors | Added CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Cache-Control: no-store`, and 400 handling |
| `SYM-01..03` | `esl.symbolic` | Nested `((x**1000)**1000)` bypassed exponent bound; 400-digit int raised `OverflowError`; `bool` accepted in Div exponent; unbounded AST depth | Added `_bound_dimension_vector`, `_MAX_AST_DEPTH = 64`, `OverflowError` -> `ValueError`, `bool` rejection, symbol/variable count bounds |
| `NUM-01` | `covariance.py`, `tensors.py` | `scale = max(1.0, max_abs)` broke scale-invariance for small-magnitude (`< 1e-10`) matrices/tensors | Replaced with `max_abs` (exact zero check when `max_abs == 0.0`) |
| `NUM-02` | `propagation.py`, `monte_carlo.py` | Affine temperature `degC` crashed `uncertainty_in_unit` and mis-scaled MC `kelvin -> degC` | Mapped offset units to `delta_degC`/`delta_degF` for uncertainty and applied affine `(slope, offset)` conversion in MC |
| `ADP-01` | `adapters/generic.py` | Bare `\r` or malformed CSV raised unhandled `_csv.Error` | Used `io.StringIO(..., newline="")`, duplicate column detection, and `try/except csv.Error` -> structured `AdapterResult` |
| `UI-01` | `studio/src/workspaces` | Narrow-screen horizontal overflow on `<pre>` JSON panels; missing stale-result indicators | Added `min-w-0` grid constraints, `whitespace-pre-wrap break-words`, error banners, and stale-input indicators |

## 4. Remaining Limitations

- **OS & Python Matrix:** Local verification executed on Windows `x86_64` with Python `3.14.3` and Node `v24.24.0`; Linux and Python `3.11`–`3.13` are configured in CI (`.github/workflows/ci.yml`) and await remote CI runner execution.
- **Native Thread Cancellation:** Shielding `asyncio.to_thread` preserves concurrency semaphore integrity on client disconnect, but Python/NumPy/SciPy threads run to completion and cannot be forcibly killed mid-call without process isolation.
- **Single-User Local Boundary:** ESL Engineering Studio is a single-user loopback workbench and does not defend against malicious code running locally under the same OS user account.

## 5. Closure Verification Evidence (v0.7.0)

### 5.1 Dependency Security Scans
- **Python (`pip-audit` via `uvx`):** Scanned all `39` exported locked packages (`numpy 2.5.5`, `pint 0.26.2`, `pydantic 2.14.4`, `scipy 1.18.1`, `sympy 1.14.0`, `fastapi 0.168.0`, `starlette 1.10.0`, `uvicorn 0.56.0`, etc.) — **0 known vulnerabilities found**.
- **Frontend (`npm audit --prefix studio` & `npm audit --prefix studio --omit=dev`):** Upgraded `katex` (`0.16.47 -> 0.18.10`, resolving `GHSA-238p-pmpm-9mq7`, plus explicit `trust: false`) and `vitest` (`3.2.7 -> 4.1.12`, resolving `GHSA-82fw-gwwq-j7x9`, `GHSA-qxg6-89mg-rqv8`, and removing vulnerable transitive `tinypool` `GHSA-5gmw-xhrv-c9v3`/`GHSA-85c8-ppgw-ccpr`). Post-remediation `npm audit` and `npm audit --omit=dev` both report **0 vulnerabilities** across `248` dependencies (`8` prod, `241` dev).
- **Supply-Chain & SBOM:** Verified `npm ci --offline` reproducibility and generated CycloneDX SBOM ([studio-sbom-v0.7.0.json](studio-sbom-v0.7.0.json)).
- **TypeScript SDK (`packages/esl-ts`):** Zero external runtime or dev dependencies (`package-lock.json` not required).

### 5.2 Coverage & Test Warnings
- **Statement + Branch Coverage (`coverage run --branch`):** `75%` overall across `4253` statements (`871` missed) and `1154` branches (`280` partial) over `176` passing pytest cases.
- **Pytest Warnings (2):**
  1. `StarletteDeprecationWarning` from `fastapi/testclient.py` (`httpx 0.29.0` with `starlette 1.10.0`).
  2. `UserWarning` from `scipy.spatial.transform.Rotation.as_euler()` intentionally triggered by `test_spatial_active_rotations_and_gimbal_lock` at the singular +90 deg ZYX gimbal-lock configuration.

### 5.3 Artifacts & Packaging
- **79 Quantity-Kind Matrix:** [quantity-kinds-matrix-v0.7.0.json](quantity-kinds-matrix-v0.7.0.json) (`79/79` verified).
- **Independent Benchmarks:** [benchmarks-v0.7.0.json](benchmarks-v0.7.0.json) (`13/13` PASS).
- **Wheel & Isolated Install:** Built `engineering_semantic_layer-0.7.0-py3-none-any.whl` and `.tar.gz`; installed into isolated venv outside repo (`ESL_VERSION=0.7.0`, `25` bundled JSON schemas, `esl info` CLI functional, `fastapi_installed=False` confirming optional Studio extra).
- **Production Browser Verification (`http://127.0.0.1:8765/`):** Authenticated `v0.7.0` (`HttpOnly` cookie), all 7 workspaces loaded, `0` console errors, `0` CSP violations, Three.js `<canvas>` & Quaternion SLERP verified, KaTeX & Buckingham Pi verified, `862x698` narrow viewport zero horizontal overflow (`847.2px <= 862px`), duplicate launch and graceful stop verified.
