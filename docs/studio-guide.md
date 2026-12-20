# ESL Engineering Studio User & Architecture Guide (`v0.6.0`)

## Installation

Install the optional Studio backend dependencies alongside ESL:

```bash
uv sync --extra studio --dev
```

Install the frontend dependencies (frontend assets in `studio/` are built separately and are not bundled inside the Python wheel):

```bash
cd studio
npm install
```

## Launching Locally

Run the local launcher (binds strictly to `127.0.0.1` with a generated session token):

```bash
uv run esl-studio
```

Or run backend and frontend separately during development:

```bash
uv run esl-studio --backend-only --no-auth
cd studio && npm run dev -- --port 5173
```

## Security & Resource Limits
- Loopback-only binding (`127.0.0.1`), strict CORS origin list, and `X-ESL-Session-Token` verification.
- 2 MB request body limit, Monte Carlo sample cap (`50,000`), symbolic AST node limit (`200`), and Buckingham Pi variable cap (`16`).
- Zero arbitrary Python execution endpoints or unrestricted filesystem access.
- Single-user local workbench only—not a multi-tenant production service.
