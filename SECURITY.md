# Security Policy — Engineering Semantic Layer (ESL)

## 1. Local-First Security Boundary

ESL is a standalone scientific Python library and an optional local-first desktop engineering workbench (**ESL Engineering Studio**).

### Trusted Components
- Local Python runtime (`src/esl/`) executing on the user's workstation.
- Local FastAPI backend (`127.0.0.1` loopback only).
- Local React/TypeScript Studio frontend served from `studio/dist/` or the local Vite dev server.

### Untrusted / Validated Inputs
- HTTP requests arriving at the local FastAPI server (subject to browser cross-origin and DNS-rebinding threats).
- Imported JSON, CSV, and engineering interchange payloads.
- User-supplied symbolic dimensional expressions.

### Out of Scope
- ESL does **not** defend against malicious software already executing locally with equivalent OS user privileges.
- ESL is a single-user local workbench and is **not** a multi-tenant internet-facing service.

## 2. Implemented Local API Controls

- **Loopback Binding:** `esl-studio` binds strictly to `127.0.0.1`.
- **Host Validation (DNS Rebinding Defense):** Only `127.0.0.1` and `localhost` are permitted by default; test-only hostnames (`testserver`) and malformed/ambiguous `Host` headers are rejected with `HTTP 403`.
- **Origin Validation:** Only explicitly configured local origins are accepted; cross-origin browser requests are rejected with `HTTP 403`.
- **Session Authorization:** All `/api/v1/*` endpoints except `/api/v1/health` require a per-launch cryptographically random `secrets.token_urlsafe(24)` token (`X-ESL-Session-Token` header or `HttpOnly; SameSite=Strict` `esl_session` cookie), compared with `hmac.compare_digest`. Conflicting header and cookie credentials are rejected with `HTTP 401`.
- **Bounded Request-Body Ingestion:** Pure ASGI middleware validates `Content-Length` (rejecting malformed/negative values with `400` and oversized values with `413`) and counts incoming `http.request` chunks incrementally, aborting with `413` as soon as received bytes exceed `2,000,000` bytes without buffering the full oversized stream.
- **Browser Security Headers:** Responses include `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, a restrictive `Content-Security-Policy` compatible with Three.js/WebGL and KaTeX, and `Cache-Control: no-store` on `/api/v1/` responses.
- **Restricted Symbolic Analyzer:** AST-based evaluation with zero `eval`/`exec`/imports/attribute traversal, bounded expression length (`1000`), AST node count (`200`), AST nesting depth (`64`), symbol count (`64`), and intermediate exponent bounds (`|exp| <= 1000`, `denominator <= 1000`).
- **Bounded Concurrency & Off-Loop Execution:** Monte Carlo runs are bounded (`max_samples <= 50,000` via API) and executed via `asyncio.to_thread` guarded by a `threading.BoundedSemaphore(8)` released only when the underlying computation finishes (via `asyncio.shield`).

## 3. Responsible Vulnerability Reporting

If you discover a security or scientific-integrity vulnerability in ESL:
1. Do **not** open a public issue with exploit details before coordination.
2. Prepare a minimal reproduction, affected version/commit, and impact description.
3. Contact the repository maintainers privately using the reporting instructions below.

## Private disclosure on GitHub

Use **Security → Report a vulnerability** when available. If the option is unavailable, request a private contact without describing the issue publicly. Include affected versions, impact and a small synthetic reproduction. Remove credentials, local account names and proprietary model data.
