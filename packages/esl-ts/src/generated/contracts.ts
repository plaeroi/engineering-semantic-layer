// AUTO-GENERATED FROM AUTHORITATIVE ESL PYTHON JSON SCHEMAS. DO NOT EDIT MANUALLY.

export type SourceKind = "measurement" | "solver" | "derived" | "estimated" | "ai_generated" | "user_input";
export type ValidationStatus = "valid" | "invalid" | "unvalidated";

export interface ProvenanceEntry {
  timestamp_utc?: string;
  operation: string;
  from_unit?: string | null;
  to_unit?: string | null;
  from_value?: number | null;
  to_value?: number | null;
  software_version?: string;
  note?: string | null;
}

export interface ProvenanceRecord {
  source_kind?: SourceKind;
  source_app?: string | null;
  source_dataset?: string | null;
  original_value: number;
  original_unit: string;
  history?: ProvenanceEntry[];
}

export interface EngineeringQuantitySchema {
  schema_version?: "0.1.0";
  value: number;
  unit: string;
  dimension: Record<string, string>;
  quantity_kind?: string | null;
  precision?: number | null;
  uncertainty?: Record<string, unknown> | null;
  reference_frame?: string | null;
  provenance: ProvenanceRecord;
  validation_status?: ValidationStatus;
}

export interface EngineeringDataset {
  schema_version?: "0.2.0";
  dataset_id: string;
  description?: string;
  fields?: Record<string, EngineeringQuantitySchema>;
  conditions?: Record<string, unknown>;
  source_metadata?: Record<string, string>;
  provenance?: ProvenanceRecord | null;
}

export interface ReferenceFrame {
  schema_version?: "0.3.0";
  frame_id: string;
  name: string;
  category: string;
  handedness?: "right_handed" | "left_handed";
  axes?: [string, string, string];
  origin_description?: string;
  length_unit?: string;
  parent_frame_id?: string | null;
  assumptions?: string[];
  provenance?: ProvenanceRecord | null;
}

export interface EngineeringVector {
  schema_version?: "0.3.0";
  components: [number, number, number];
  unit: string;
  dimension: Record<string, string>;
  quantity_kind?: string | null;
  reference_frame: string;
  category?: string;
  provenance: ProvenanceRecord;
}

export interface StandardUncertainty {
  value: number;
  unit: string;
  dimension: Record<string, string>;
  source_type?: string;
  source_id?: string | null;
  assumptions?: string[];
}

export interface UncertainQuantity {
  schema_version?: "0.4.0";
  nominal: EngineeringQuantitySchema;
  standard_uncertainty: StandardUncertainty;
  distribution?: Record<string, unknown> | null;
  assumptions?: string[];
}

export interface SourceApplication {
  name: string;
  version?: string | null;
  vendor?: string | null;
}

export interface EngineeringEnvelope {
  envelope_version?: "0.5.0";
  payload_schema_id: string;
  payload_schema_version: string;
  source_application: SourceApplication;
  domain?: string;
  assumptions?: string[];
  reference_conditions?: Record<string, unknown>;
  reference_frame?: string | null;
  provenance?: ProvenanceRecord | null;
  payload: Record<string, unknown>;
}

export const EXPORTED_SCHEMA_FILES: readonly string[] = [
  "aerodynamic_polar.v0.5.0.schema.json",
  "boundary_condition.v0.2.0.schema.json",
  "cad_cae_interchange.v0.5.0.schema.json",
  "correlation_matrix.v0.4.0.schema.json",
  "covariance_matrix.v0.4.0.schema.json",
  "dimensional_analysis_report.v0.4.0.schema.json",
  "engineering_dataset.v0.2.0.schema.json",
  "engineering_envelope.v0.5.0.schema.json",
  "engineering_tensor.v0.3.0.schema.json",
  "engineering_vector.v0.3.0.schema.json",
  "equation_validation_report.v0.4.0.schema.json",
  "euler_angles.v0.3.0.schema.json",
  "material_property_set.v0.2.0.schema.json",
  "measurement.v0.2.0.schema.json",
  "monte_carlo_result.v0.4.0.schema.json",
  "propagation_result.v0.4.0.schema.json",
  "provenance_graph.v0.4.0.schema.json",
  "quantity.v0.1.0.schema.json",
  "quaternion.v0.3.0.schema.json",
  "reference_frame.v0.3.0.schema.json",
  "rigid_transformation.v0.3.0.schema.json",
  "rotation_matrix.v0.3.0.schema.json",
  "simulation_metadata.v0.4.0.schema.json",
  "uncertain_quantity.v0.4.0.schema.json",
  "uncertainty_budget.v0.4.0.schema.json",
];
