# Engineering Semantic Layer (ESL)

Engineers exchanging quantities between tools can start with this **experimental preview**. Check physical dimensions, convert engineering quantities and transform coordinates with provenance.

[Release notes](RELEASE_NOTES.md) · [Wider ecosystem and tested integrations](ECOSYSTEM.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Apache-2.0 license](LICENSE)

## First run and checks

From a clean checkout with Python 3.14 in an activated virtual environment with uv available, run the following commands. Use a fresh working directory for examples that write results.

~~~shell
uv sync --dev
uv run python examples/quickstart_workflows.py
uv run pytest -q
~~~

Transforms depend on frame conventions. Euler representations can be singular. Treat local launcher scripts as trusted code.

**Engineering Semantic Layer (ESL)** is a standalone, open-source Python scientific data-intelligence framework for representing, validating, converting, and auditing engineering quantities, materials, boundary conditions, measurements, and datasets with explicit physical meaning.

> **Status:** `v0.8.0` (Phase 6 — Interactive Engineering Studio). ESL is scientific data infrastructure, **not** a certified engineering verification system. See [docs/limitations.md](docs/limitations.md), [docs/mathematical-conventions.md](docs/mathematical-conventions.md), and [docs/studio-guide.md](docs/studio-guide.md).

## Capabilities in 0.8.0

The Python distribution and Studio are 0.8.0. Parenthetical release labels below identify when features appeared. The TypeScript SDK in `packages/esl-ts` is separately versioned at 0.5.0. Use the SDK from this checkout with the supplied schema fixtures. No compatibility with arbitrary newer schemas is implied.
- **SI Dimensional Analysis:** Exact rational exponents (`fractions.Fraction`) over the 7 SI base dimensions ($M, L, T, I, \Theta, N, J$).
- **Unit Engine:** Pint-backed parsing, normalization, compatibility checking, and conversion across SI, Imperial, US customary, and aerospace units.
- **Temperature Semantics:** Strict separation of affine absolute temperatures (`degC`, `degF`, `K`) from differential temperature intervals (`delta_degC`, `delta_degF`, `delta_K`).
- **Expanded Domain Registries:** 79+ quantity kinds across `general`, `aerospace`, `mechanical`, `fluid_mechanics`, `thermodynamics`, and `electromagnetics` with contextual force grouping (`lift_force`, `drag_force`, `thrust`).
- **Configurable Validation Profiles:** Domain-scoped rules with `PASS`, `FAIL`, `NOT_APPLICABLE`, and `INSUFFICIENT_CONTEXT` outcomes across `general`, `aerospace`, `fluid_mechanics`, `thermodynamics`, `linear_isotropic_elasticity`, and `experimental_measurements` profiles.
- **Compatibility Engine:** `CompatibilityEngine` for comparing quantities and `EngineeringDataset` instances with deterministic diagnostics and zero input mutation.
- **Spatial Engineering (`v0.3.0`):** `ReferenceFrame`, `EngineeringVector`, `RotationMatrix` (SO(3)), `Quaternion`, `EulerAngles`, `RigidTransformation` (SE(3)), static `FrameGraph`, and scoped 3x3 `EngineeringTensor`.
- **Uncertainty & Symbolic Intelligence (`v0.4.0`):** `UncertainQuantity`, `CovarianceMatrix`, `CorrelationMatrix`, `propagate_first_order()`, `propagate_monte_carlo()`, AST-safe `SymbolicDimensionAnalyzer`, exact rational `compute_buckingham_pi()`, `SimulationMetadata` validation, and `ProvenanceGraph` DAG.
- **Interoperability & CLI (`v0.5.0`):** `EngineeringEnvelope`, `SchemaRegistry`, `AdapterRegistry`, TypeScript SDK (`packages/esl-ts/`), bounded MCP `OperationSpec` catalog, and `esl` CLI.
- **Engineering Studio (`v0.6.0`):** Optional local-first FastAPI backend (`esl[studio]`) + React/TypeScript/Three.js/KaTeX workbench (`studio/`) launched via `esl-studio`, with PEP 562 lazy imports (`~29.8 ms` cold `import esl`).

## Installation

Using [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync --dev
# Optional Engineering Studio backend dependencies:
uv sync --extra studio --dev
```

## Quick Start

```python
from esl import CompatibilityEngine, Provenance, Quantity, SourceKind, ValidationProfile, validate

span = Quantity(
    3530.0,
    "mm",
    kind="length",
    provenance=Provenance(source_kind=SourceKind.MEASUREMENT, source_app="CAD"),
)
span_m = span.to("m")

report = validate(
    Quantity(-0.2, "dimensionless", kind="poissons_ratio"),
    profile=ValidationProfile.LINEAR_ISOTROPIC_ELASTICITY,
    context={"constitutive_model": "linear_isotropic_elastic"},
)
assert report.is_valid

compat = CompatibilityEngine().compare_quantities(span_m, span)
assert compat.conversion_required
```

## Verification

```bash
uv run pytest -v
uv run ruff check src tests
uv run mypy src
uv run python examples/quickstart_workflows.py
uv run python examples/phase2_engineering_intelligence.py
uv run python examples/phase3_spatial_engineering.py
uv run python examples/phase4_scientific_intelligence.py
uv run python examples/phase5_interoperability.py
uv run esl --version
node --test packages/esl-ts/tests/interop.test.ts
cd studio && npm ci && npm run typecheck && npm run test && npm run build
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).

## Public preview

Experimental local release. Release checks used Windows with Python 3.14. Other platforms depend on the tested configurations for each component. Dimensional and rotation checks apply to supported units and conventions. Install Studio dependencies separately.

After installing development dependencies, run `python -m pytest` from the repository root. See [license](LICENSE), [contributing](CONTRIBUTING.md) and [security reporting](SECURITY.md).
