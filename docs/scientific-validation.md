# Scientific Validation Strategy

ESL verifies scientific correctness using four complementary test layers:

1. **Unit Tests (`tests/unit/`):** Verify SI dimensional algebra (`DimensionVector`), rational exponents, unit parsing, compatibility checks, and rejection of invalid/non-finite inputs.
2. **Scientific Reference Workflows (`tests/scientific/`):**
   - Geometry scale conversion (`3530 mm -> 3.53 m`) with provenance preservation.
   - Dimensional mismatch rejection (`Pa + m/s` raises `DimensionalMismatchError`).
   - Absolute vs. differential temperature semantics (`25 degC -> 298.15 K`, `25 delta_degC -> 25 delta_K`, rejection of `abs + abs` and `scalar * abs`).
   - Semantic incompatibility (`torque` in `N*m` vs. `energy` in `J` rejected; `force * length` leaves `quantity_kind=None` until disambiguated).
   - Domain-scoped physical constraints (`thermodynamic_temperature >= 0 K`, `absolute_pressure >= 0 Pa`, negative `gauge_pressure` permitted).
3. **Property-Based Invariants (`tests/property/`):** Hypothesis tests verifying conversion round-trips (`rtol=1e-11, atol=1e-12`) and dimensional group laws.
4. **Serialization Conformance (`tests/serialization/`):** JSON round-trip preservation of value, unit, dimension, `quantity_kind`, `validation_status`, and `provenance`, plus rejection of tampered dimensions, `bool` values, extra fields, and non-finite provenance floats.
5. **Phase 2 Engineering Intelligence (`tests/scientific/test_phase2_*.py`):**
   - Domain registry verification across all 79+ quantity kinds and contextual force operations.
   - Validation profile checks avoiding arbitrary universal bounds (valid negative gauge pressure, negative lift coefficient, negative thermal expansion, supersonic Mach, auxetic Poisson's ratio) and returning `INSUFFICIENT_CONTEXT` when constitutive assumptions are missing.
   - Illustrative isotropic linear elastic analytical reference ($E = 210\text{ GPa}, \nu = 0.3 \Rightarrow G \approx 80.76923077\text{ GPa}, K = 175\text{ GPa}$) and constitutive-model gating.
   - `CompatibilityEngine` quantity and dataset checks, `BoundaryCondition` validation, and `Measurement` invariant checks.
6. **Phase 3 Spatial Engineering (`tests/scientific/test_phase3_*.py`, `tests/property/test_phase3_invariants.py`):**
   - `RotationMatrix` SO(3) orthogonality, determinant `+1`, `+90 deg` Z-axis active rotation, reflection/scaling/shear rejection, and SciPy cross-checks.
   - `Quaternion` unit norm, `q ~ -q` orientation equivalence, inverse, near-180° stability, SLERP, and `EulerAngles` gimbal-lock detection.
   - `RigidTransformation` point vs. free-vector semantics, `FrameGraph` multi-step resolution, cycle conflict detection, handedness rejection, and `EngineeringTensor` orthogonal similarity invariants.
7. **Phase 4 Advanced Scientific Capabilities (`tests/scientific/test_phase4_*.py`, `tests/property/test_phase4_invariants.py`):**
   - Analytical uncertainty propagation cases A–E (independent, correlated, cancellation, aerospace lift $u(L)=980\text{ N}$, nonlinear $Y=X^2$ Monte Carlo vs. first-order limitation).
   - Covariance PSD/symmetry/bounds rejection (Case F), symbolic dimensional checks (Case G), exact rational Buckingham Pi (Case H), and simulation metadata / `ProvenanceGraph` DAG checks (Case I).
