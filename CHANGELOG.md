# Changelog

All notable changes to Engineering Semantic Layer (ESL) will be documented in this file.

## Unreleased
### Fixed
- Preserve millikelvin and Rankine scales when adding or subtracting a temperature difference. Regression coverage includes both addition orders and Celsius/Fahrenheit compatibility.

## [0.8.0] - 2026-12-12
### Added
- `esl.math`: Numerical diagnostics (`compute_error_metrics`, `diagnose_matrix_conditioning`, `diagnose_linear_system`) and engineering mathematics (`lu_decompose`, `qr_decompose`, `svd_decompose`, `cholesky_decompose`, `eigen_analysis`, `solve_linear_system`, `interpolate_1d`, `integrate_samples`, `integrate_callable`, `solve_nonlinear_root`).
- `esl.aerospace`: ISA 1976 / ISO 2533 standard atmosphere (`isa_atmosphere` for `0–32 km`) and unit-checked flight relations (`mach_number`, `dynamic_pressure`, `reynolds_number`, `aerodynamic_coefficients`).
- `esl.datasets.intelligence`: Unit-normalized statistical summaries, missing-data detection, Tukey IQR / modified Z-score outlier diagnostics (`summarize_dataset`), and cross-dataset comparison (`compare_datasets`).
- Studio API endpoints (`/api/v1/math/linear-solve`, `/api/v1/math/calculus`, `/api/v1/aerospace/isa`, `/api/v1/datasets/analyze`) and `Math, ISA & Diagnostics` Studio workspace.

## [0.7.0] - 2026-12-12
### Security & Scientific Assurance
- Replaced `await request.body()` buffering with pure ASGI `_BoundedSecurityMiddleware` enforcing incremental chunked body bounds (`<= 2 MB`), strict `Host` validation (rejecting `testserver` by default), `Content-Length` validation, conflicting credential rejection, and security headers (`CSP`, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Cache-Control: no-store`).
- Offloaded Studio Monte Carlo runs to `asyncio.to_thread` with `asyncio.shield` and `threading.BoundedSemaphore(8)` so client disconnects never release concurrency slots prematurely.
- Hardened `SymbolicDimensionAnalyzer` with `_bound_dimension_vector` (preventing nested exponentiation overflow), `_MAX_AST_DEPTH = 64`, `OverflowError -> ValueError` handling, `bool` rejection in rational exponents, and symbol/variable count bounds.
- Fixed scale-invariant validation in `CovarianceMatrix` and `EngineeringTensor` (removing the `1.0` floor on `max_abs`), affine temperature uncertainty units in `propagate_first_order`, and affine temperature sample conversion in `propagate_monte_carlo`.
- Hardened `CSVDatasetAdapter` against bare `\r`, duplicate columns, and `csv.Error` parsing failures.
- Fixed narrow-viewport `<pre>` horizontal overflow and added stale-result indicators and error banners in Engineering Studio workspaces.
- Upgraded frontend dependencies (`katex` `0.16.47 -> 0.18.10` with explicit `trust: false`, `vitest` `3.2.7 -> 4.1.12`) eliminating all reported `npm audit` vulnerabilities, and added CycloneDX SBOM (`docs/studio-sbom-v0.7.0.json`).
- Added independent scientific benchmark suite (`docs/benchmarks-v0.7.0.json`), 79-kind verification matrix (`docs/quantity-kinds-matrix-v0.7.0.json`), security regression tests, launcher safety tests, bounded fuzz tests, `SECURITY.md`, and `docs/assurance-v0.7.0.md`.

## [0.6.1] - 2026-12-12
### Fixed & Hardened
- Enforced `Host` (`127.0.0.1`/`localhost`) and `Origin` validation, chunked/missing `Content-Length` 2 MB body cap, and concurrency semaphore on Studio Monte Carlo endpoints.
- Bounded symbolic expression length (`<= 1000` chars) and exponent magnitude/denominator (`<= 1000`).
- Upgraded `SpatialViewport3D` to quaternion SLERP + point-only translation interpolation.
- Added React `lazy()` code-splitting for Studio workspaces and bundled `schemas/` in the Python wheel.

## [0.6.0] - 2026-12-12
### Added
- Optional local-first ESL Engineering Studio backend (`esl.studio.app`, `esl.studio.launcher`, `esl-studio` script) using FastAPI and Uvicorn with loopback binding, session-token auth, and payload/resource limits.
- React + TypeScript + Vite + Three.js + KaTeX + Tailwind CSS frontend (`studio/`) with Overview, Quantity & Compatibility, 3D Spatial & Tensors, Materials & BCs, Uncertainty & Monte Carlo, Symbolic & Buckingham Pi, and Simulation/Provenance/Interop workspaces.
- PEP 562 lazy module loading in `esl.__init__` reducing cold `import esl` from `3760.5 ms` to `29.8 ms`.
- FastAPI integration tests, Vitest + React Testing Library tests, and live browser verification.

## [0.5.0] - 2026-12-12
### Added
- `esl.interchange`: `EngineeringEnvelope`, `SourceApplication`, `SchemaRegistry`, `pack_envelope()`, `unpack_envelope()`, `validate_envelope()`.
- `esl.adapters`: `AdapterRegistry`, `JSONInterchangeAdapter`, `CSVDatasetAdapter`, `NumericalDatasetAdapter`, `AirfoilInterchangeAdapter`, `CADCAEInterchangeAdapter`, `CFDInterchangeAdapter`.
- `esl.catalog`: Transport-neutral, bounded 14-operation `OperationSpec` catalog for future Open Engineering MCP integration.
- `esl.cli`: `esl` CLI entry point (`info`, `quantities`, `units`, `validate`, `compare`, `schema`, `adapter`, `catalog`, `dimensional`).
- `packages/esl-ts/`: TypeScript interoperability SDK with schema-derived interfaces, runtime structural validators, and cross-language fixture tests.

## [0.4.0] - 2026-12-12
### Added
- `esl.uncertainty`: `UncertainQuantity`, `StandardUncertainty`, `RelativeUncertainty`, `ExpandedUncertainty`, `DistributionSpecification`, `CovarianceMatrix`, `CorrelationMatrix`, `propagate_first_order()`, `estimate_numerical_jacobian()`, `propagate_monte_carlo()`, and `summarize_samples()`.
- `esl.symbolic`: AST-safe `SymbolicDimensionAnalyzer` and SymPy exact rational `compute_buckingham_pi()`.
- `esl.simulation`: `SimulationMetadata` and `validate_simulation_metadata()`.
- `esl.provenance.graph`: Acyclic parent-linked `ProvenanceGraph` alongside `ProvenanceRecord`.
- Exported `0.4.0` JSON Schemas in `schemas/`, Phase 4 tests, and `examples/phase4_scientific_intelligence.py`.

## [0.3.0] - 2026-12-12
### Added
- `esl.spatial` module (`ReferenceFrame`, `EngineeringVector`, `RotationMatrix`, `Quaternion`, `EulerAngles`, `RigidTransformation`, `FrameGraph`, `EngineeringTensor`).
- `CompatibilityEngine.compare_vectors()` integrating `FrameGraph` path resolution and handedness checks.
- Exported `0.3.0` spatial JSON Schemas in `schemas/` and documented conventions in `docs/mathematical-conventions.md`.
- Added `examples/phase3_spatial_engineering.py` and Phase 3 scientific & Hypothesis property tests.

## [0.2.0] - 2026-12-12
### Added
- Expanded domain quantity-kind registries (`esl.domains`) covering aerospace, mechanical/structural, fluid mechanics, thermodynamics/heat transfer, and electromagnetics (79+ quantity kinds total) with contextual force grouping.
- Configurable validation profiles (`ValidationProfile`) and `ValidationOutcome` (`PASS`, `FAIL`, `NOT_APPLICABLE`, `INSUFFICIENT_CONTEXT`) plus unified `DiagnosticCode` values.
- `CompatibilityEngine` (`esl.compatibility`) for deterministic quantity and dataset compatibility assessments without mutating inputs.
- Versioned (`0.2.0`) engineering contracts for `MaterialPropertySet` (including isotropic linear elastic consistency checks), `BoundaryCondition`, `Measurement`/`MeasurementSeries`, and `EngineeringDataset`, with exported JSON Schemas in `schemas/`.
- Phase 2 scientific verification tests and `examples/phase2_engineering_intelligence.py`.

## [0.1.0] - 2026-12-12
### Added
- 7-SI-base `DimensionVector` with exact `Fraction` exponents.
- Pint-backed `UnitEngine` with SI, Imperial, US customary, aerospace units, and explicit affine vs. differential temperature guards.
- `QuantityKind` registry distinguishing semantically incompatible quantities (e.g., `torque` vs. `energy`).
- Immutable scalar `Quantity` with dimensionally and semantically checked arithmetic.
- Rule-based `validate()` framework with explicit `assumptions` and `limitations` metadata.
- Immutable `ProvenanceRecord` and `SourceKind` audit trails.
- Versioned Pydantic v2 JSON serialization (`schema_version = "0.1.0"`) and exported JSON Schema (`schemas/quantity.v0.1.0.schema.json`).
- Unit, scientific, Hypothesis property-based, and serialization test suites.
