export interface ApiError {
  status: number;
  detail: string;
}

const DEFAULT_API_URL =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_ESL_API_URL ??
  (typeof window !== "undefined" &&
  window.location?.origin &&
  !window.location.origin.includes(":5173") &&
  window.location.origin.startsWith("http")
    ? window.location.origin
    : "http://127.0.0.1:8765");

const DEFAULT_TOKEN =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_ESL_SESSION_TOKEN ?? "";

export class EslApiClient {
  baseUrl: string;
  sessionToken: string;

  constructor(baseUrl = DEFAULT_API_URL, sessionToken = DEFAULT_TOKEN) {
    this.baseUrl = baseUrl.replace(/\/$/, "");
    this.sessionToken = sessionToken;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };
    if (this.sessionToken) {
      headers["X-ESL-Session-Token"] = this.sessionToken;
    }
    const resp = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      credentials: "same-origin",
      headers: { ...headers, ...(init?.headers as Record<string, string> | undefined) },
    });
    const body = await resp.json().catch(() => ({ detail: resp.statusText }));
    if (!resp.ok) {
      throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${resp.status}`);
    }
    return body as T;
  }

  health() {
    return this.request<{ status: string; version: string }>("/api/v1/health");
  }

  capabilities() {
    return this.request<{
      version: string;
      schema_versions: string[];
      domains: string[];
      quantity_kinds_count: number;
      validation_profiles: string[];
      schemas_count: number;
      adapters: Array<{
        adapter_id: string;
        application_name: string;
        is_live_integration: boolean;
        limitations: string[];
      }>;
      catalog_operations_count: number;
      limitations: string[];
    }>("/api/v1/capabilities");
  }

  quantityKinds(domain?: string) {
    const qs = domain ? `?domain=${encodeURIComponent(domain)}` : "";
    return this.request<
      Array<{
        name: string;
        display_name: string;
        domain: string;
        default_si_unit: string;
        dimension: Record<string, string>;
        dimension_si: string;
        is_affine: boolean;
        description: string;
      }>
    >(`/api/v1/quantities/kinds${qs}`);
  }

  convertQuantity(payload: {
    value: number;
    from_unit: string;
    to_unit: string;
    kind: string | null;
    profile?: string;
  }) {
    return this.request<{
      original: Record<string, unknown>;
      converted: Record<string, unknown>;
      dimension_si: string;
      validation: { is_valid: boolean; outcome: string; issues: Array<{ code: string; severity: string; message: string }> };
    }>("/api/v1/quantities/convert", { method: "POST", body: JSON.stringify(payload) });
  }

  quantityArithmetic(payload: {
    left: { value: number; unit: string; kind: string | null };
    right: { value: number; unit: string; kind: string | null };
    operation: "add" | "subtract" | "multiply" | "divide";
  }) {
    return this.request<{ result: Record<string, unknown>; dimension_si: string }>(
      "/api/v1/quantities/arithmetic",
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  compareQuantities(payload: {
    left: { value: number; unit: string; kind: string | null };
    right: { value: number; unit: string; kind: string | null };
    left_frame?: string | null;
    right_frame?: string | null;
    reference_pressure?: { value: number; unit: string; kind: string | null } | null;
  }) {
    return this.request<{
      status: string;
      is_compatible: boolean;
      conversion_required: boolean;
      summary: string;
      issues: Array<{ code: string; severity: string; message: string }>;
    }>("/api/v1/compatibility/quantities", { method: "POST", body: JSON.stringify(payload) });
  }

  transformVector(payload: {
    components: [number, number, number];
    unit: string;
    kind: string | null;
    category: string;
    source_frame: string;
    target_frame: string;
    rotation_axis: [number, number, number];
    rotation_angle_deg: number;
    translation: [number, number, number];
    translation_unit: string;
  }) {
    return this.request<{
      original: { components: [number, number, number]; unit: string; reference_frame: string; category: string };
      transformed: { components: [number, number, number]; unit: string; reference_frame: string; category: string };
      rotation_matrix: number[][];
      quaternion_xyzw: [number, number, number, number];
      homogeneous_matrix: number[][];
    }>("/api/v1/spatial/vector/transform", { method: "POST", body: JSON.stringify(payload) });
  }

  analyzeOrientation(payload: Record<string, unknown>) {
    return this.request<{
      matrix: number[][];
      quaternion_xyzw: [number, number, number, number];
      negated_quaternion_xyzw: [number, number, number, number];
      q_and_neg_q_equivalent: boolean;
      quaternion_norm: number;
      determinant: number;
      orthogonality_residual: number;
      euler: { angles: [number, number, number]; sequence: string; intrinsic: boolean; unit: string };
      is_gimbal_lock: boolean;
    }>("/api/v1/spatial/orientation/analyze", { method: "POST", body: JSON.stringify(payload) });
  }

  analyzeTensor(payload: Record<string, unknown>) {
    return this.request<{
      original: { components: number[][]; unit: string };
      rotated: { components: number[][]; unit: string };
      is_symmetric: boolean;
      trace: number;
      principal_values: [number, number, number] | null;
      invariants: [number, number, number];
    }>("/api/v1/spatial/tensor/analyze", { method: "POST", body: JSON.stringify(payload) });
  }

  validateMaterial(payload: Record<string, unknown>) {
    return this.request<{
      report: {
        is_valid: boolean;
        outcome: string;
        issues: Array<{ code: string; severity: string; message: string; expected_condition?: string; actual_condition?: string }>;
      };
    }>("/api/v1/materials/validate", { method: "POST", body: JSON.stringify(payload) });
  }

  validateBoundaryCondition(payload: Record<string, unknown>) {
    return this.request<{
      is_valid: boolean;
      outcome: string;
      issues: Array<{ code: string; severity: string; message: string }>;
    }>("/api/v1/boundary-conditions/validate", { method: "POST", body: JSON.stringify(payload) });
  }

  validateCovariance(payload: Record<string, unknown>) {
    return this.request<{
      valid: boolean;
      covariance: { matrix: number[][]; units: string[] };
      correlation: { matrix: number[][] };
      standard_uncertainties: number[];
      eigenvalues: number[];
    }>("/api/v1/uncertainty/covariance/validate", { method: "POST", body: JSON.stringify(payload) });
  }

  propagateUncertainty(payload: Record<string, unknown>) {
    return this.request<{
      output: { nominal: { value: number; unit: string }; standard_uncertainty: { value: number; unit: string } };
      sensitivities: Record<string, number>;
      budget: {
        combined_standard_uncertainty: number;
        is_correlated: boolean;
        entries: Array<{
          variable_name: string;
          sensitivity_coefficient: number;
          input_standard_uncertainty: number;
          variance_contribution: number | null;
        }>;
      };
      assumptions: string[];
    }>("/api/v1/uncertainty/propagate", { method: "POST", body: JSON.stringify(payload) });
  }

  runMonteCarlo(payload: Record<string, unknown>) {
    return this.request<{
      requested_samples: number;
      valid_samples: number;
      invalid_samples: number;
      seed: number;
      summary: {
        mean: number;
        sample_std: number;
        median: number;
        q025: number;
        q975: number;
        minimum: number;
        maximum: number;
        unit: string;
      };
      assumptions: string[];
    }>("/api/v1/uncertainty/monte-carlo", { method: "POST", body: JSON.stringify(payload) });
  }

  validateSymbolic(payload: { equation: string; symbols: Record<string, Record<string, string>> }) {
    return this.request<{
      is_dimensionally_consistent: boolean;
      resulting_dimension: Record<string, string> | null;
      issues: Array<{ code: string; message: string }>;
      note: string;
    }>("/api/v1/symbolic/validate", { method: "POST", body: JSON.stringify(payload) });
  }

  buckinghamPi(payload: {
    variables: Array<{ symbol: string; dimension: Record<string, string> }>;
    repeating_variables?: string[] | null;
  }) {
    return this.request<{
      dimensional_matrix_rank: number;
      null_space_dimension: number;
      pi_groups: Array<{ name: string; exponents: Record<string, string>; expression: string; is_dimensionless: boolean }>;
      assumptions: string[];
    }>("/api/v1/symbolic/buckingham-pi", { method: "POST", body: JSON.stringify(payload) });
  }

  validateSimulation(payload: Record<string, unknown>) {
    return this.request<{
      is_consistent: boolean;
      outcome: string;
      issues: Array<{ code: string; severity: string; message: string }>;
    }>("/api/v1/simulation/validate", { method: "POST", body: JSON.stringify(payload) });
  }

  inspectProvenance(payload: Record<string, unknown>) {
    return this.request<{
      graph: {
        nodes: Array<{ node_id: string; label: string; source_kind: string; unit?: string; value?: number }>;
        edges: Array<{ parent_id: string; child_id: string; operation: string }>;
      };
      ancestors: Record<string, string[]>;
    }>("/api/v1/provenance/inspect", { method: "POST", body: JSON.stringify(payload) });
  }

  listSchemas() {
    return this.request<Array<{ schema_id: string; version: string }>>("/api/v1/schemas");
  }

  getSchema(schemaId: string, version: string) {
    return this.request<Record<string, unknown>>(`/api/v1/schemas/${schemaId}/${version}`);
  }

  importCsv(payload: Record<string, unknown>) {
    return this.request<{
      success: boolean;
      datasets: Array<Record<string, unknown>>;
      issues: Array<{ code: string; message: string }>;
    }>("/api/v1/interchange/csv-import", { method: "POST", body: JSON.stringify(payload) });
  }

  solveLinearSystem(payload: { matrix: number[][]; rhs: number[]; decomposition: "lu" | "qr" | "svd" | "cholesky" }) {
    return this.request<{
      solve: {
        solution: number[];
        diagnostics: {
          condition_number_2: number;
          residual_norm_2: number;
          estimated_precision_loss_digits: number;
          is_well_conditioned: boolean;
        };
      };
      decomposition: { method: string; reconstruction_error: number };
    }>("/api/v1/math/linear-solve", { method: "POST", body: JSON.stringify(payload) });
  }

  runCalculus(payload: { x: number[]; y: number[]; x_query?: number[]; interp_method: "linear" | "cubic"; integral_method: "trapezoid" | "simpson" }) {
    return this.request<{
      integration: { method: string; integral: number };
      interpolation: { method: string; x_query: number[]; y_interp: number[] } | null;
    }>("/api/v1/math/calculus", { method: "POST", body: JSON.stringify(payload) });
  }

  computeAerospaceIsa(payload: { altitude: number; altitude_unit: string; velocity: number; velocity_unit: string; ref_length: number; ref_area: number; lift?: number; drag?: number }) {
    return this.request<{
      atmosphere: { altitude_m: number; temperature_k: number; pressure_pa: number; density_kg_m3: number; speed_of_sound_m_s: number; dynamic_viscosity_pa_s: number; layer_name: string };
      mach: number;
      dynamic_pressure_pa: number;
      reynolds_number: number;
      coefficients: { lift_coefficient: number | null; drag_coefficient: number | null; lift_to_drag: number | null } | null;
      profile: Array<{ altitude_m: number; temperature_k: number; density_kg_m3: number }>;
    }>("/api/v1/aerospace/isa", { method: "POST", body: JSON.stringify(payload) });
  }

  analyzeDatasets(payload: { datasets: Array<Record<string, unknown>>; iqr_factor: number }) {
    return this.request<{
      record_count: number;
      field_summaries: Record<string, { field_name: string; unit: string; valid_count: number; missing_count: number; mean: number | null; sample_std: number | null; outlier_indices_iqr: number[] }>;
    }>("/api/v1/datasets/analyze", { method: "POST", body: JSON.stringify(payload) });
  }
}

export const defaultClient = new EslApiClient();
