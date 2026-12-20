# AGENTS.md — Engineering Semantic Layer (ESL)

## Project Purpose
ESL is a scientific data-intelligence library for engineering quantities, dimensional analysis, unit semantics, physical constraints, and provenance. It has **zero runtime dependency** on Open Engineering MCP.

## Architecture & Conventions
- **Package root:** `src/esl/`
- **Public API:** Curated exports in `src/esl/__init__.py`. Do not leak internal Pint `UnitRegistry` objects across the public API.
- **Immutability:** `Quantity`, `DimensionVector`, `ProvenanceRecord`, `ValidationIssue`, and `ValidationReport` are immutable. Operations return new instances with appended provenance.
- **No silent repair:** Reject non-finite values (`NaN`, `±inf`), incompatible dimensions, incompatible quantity kinds, and affine/differential temperature mismatches explicitly.
- **Rule metadata:** Every `PhysicalConstraint` must declare `rule_id`, `assumptions`, and `limitations`.

## Verification Commands
Run after every code change:
```bash
uv run ruff check src tests
uv run mypy src
uv run pytest -v
```
