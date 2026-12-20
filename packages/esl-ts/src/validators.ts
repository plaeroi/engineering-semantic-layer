import type {
  EngineeringDataset,
  EngineeringEnvelope,
  EngineeringQuantitySchema,
  EngineeringVector,
  UncertainQuantity,
} from "./generated/contracts.ts";

export interface TsValidationIssue {
  code: string;
  message: string;
  path?: string;
}

export interface TsValidationResult<T> {
  valid: boolean;
  data?: T;
  issues: TsValidationIssue[];
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

const QUANTITY_KEYS = new Set([
  "schema_version",
  "value",
  "unit",
  "dimension",
  "quantity_kind",
  "precision",
  "uncertainty",
  "reference_frame",
  "provenance",
  "validation_status",
]);

export function validateQuantityContract(input: unknown): TsValidationResult<EngineeringQuantitySchema> {
  const issues: TsValidationIssue[] = [];
  if (!isPlainObject(input)) {
    return { valid: false, issues: [{ code: "SCHEMA_TYPE_ERROR", message: "Quantity must be an object." }] };
  }
  for (const key of Object.keys(input)) {
    if (!QUANTITY_KEYS.has(key)) {
      issues.push({ code: "UNKNOWN_FIELD", message: `Unknown field '${key}' is forbidden.`, path: key });
    }
  }
  if (input.schema_version !== undefined && input.schema_version !== "0.1.0") {
    issues.push({
      code: "UNSUPPORTED_SCHEMA_VERSION",
      message: `Unsupported quantity schema_version '${String(input.schema_version)}'.`,
      path: "schema_version",
    });
  }
  if (!isFiniteNumber(input.value)) {
    issues.push({ code: "INVALID_NUMERIC_VALUE", message: "value must be a finite number.", path: "value" });
  }
  if (typeof input.unit !== "string" || input.unit.trim().length === 0) {
    issues.push({ code: "MISSING_UNIT", message: "unit must be a non-empty string.", path: "unit" });
  }
  if (!isPlainObject(input.dimension)) {
    issues.push({ code: "INVALID_DIMENSION", message: "dimension must be an object.", path: "dimension" });
  }
  if (!isPlainObject(input.provenance) || !isFiniteNumber(input.provenance.original_value)) {
    issues.push({
      code: "INVALID_PROVENANCE",
      message: "provenance must be an object with finite original_value.",
      path: "provenance",
    });
  }
  if (issues.length > 0) {
    return { valid: false, issues };
  }
  return { valid: true, data: input as unknown as EngineeringQuantitySchema, issues: [] };
}

export function validateDatasetContract(input: unknown): TsValidationResult<EngineeringDataset> {
  const issues: TsValidationIssue[] = [];
  if (!isPlainObject(input)) {
    return { valid: false, issues: [{ code: "SCHEMA_TYPE_ERROR", message: "Dataset must be an object." }] };
  }
  if (input.schema_version !== "0.2.0") {
    issues.push({
      code: "UNSUPPORTED_SCHEMA_VERSION",
      message: `Unsupported dataset schema_version '${String(input.schema_version)}'.`,
      path: "schema_version",
    });
  }
  if (typeof input.dataset_id !== "string" || input.dataset_id.length === 0) {
    issues.push({ code: "MISSING_DATASET_ID", message: "dataset_id is required.", path: "dataset_id" });
  }
  if (isPlainObject(input.fields)) {
    for (const [name, qVal] of Object.entries(input.fields)) {
      const res = validateQuantityContract(qVal);
      if (!res.valid) {
        for (const iss of res.issues) {
          issues.push({ ...iss, path: `fields.${name}.${iss.path ?? ""}` });
        }
      }
    }
  }
  return issues.length === 0
    ? { valid: true, data: input as unknown as EngineeringDataset, issues: [] }
    : { valid: false, issues };
}

export function validateVectorContract(input: unknown): TsValidationResult<EngineeringVector> {
  const issues: TsValidationIssue[] = [];
  if (!isPlainObject(input)) {
    return { valid: false, issues: [{ code: "SCHEMA_TYPE_ERROR", message: "Vector must be an object." }] };
  }
  if (input.schema_version !== "0.3.0") {
    issues.push({
      code: "UNSUPPORTED_SCHEMA_VERSION",
      message: `Unsupported vector schema_version '${String(input.schema_version)}'.`,
      path: "schema_version",
    });
  }
  if (
    !Array.isArray(input.components) ||
    input.components.length !== 3 ||
    !input.components.every(isFiniteNumber)
  ) {
    issues.push({
      code: "INVALID_VECTOR_COMPONENTS",
      message: "components must be a 3-element array of finite numbers.",
      path: "components",
    });
  }
  if (typeof input.reference_frame !== "string" || input.reference_frame.trim().length === 0) {
    issues.push({
      code: "MISSING_REFERENCE_FRAME",
      message: "reference_frame must be a non-empty string.",
      path: "reference_frame",
    });
  }
  return issues.length === 0
    ? { valid: true, data: input as unknown as EngineeringVector, issues: [] }
    : { valid: false, issues };
}

export function validateUncertainQuantityContract(input: unknown): TsValidationResult<UncertainQuantity> {
  const issues: TsValidationIssue[] = [];
  if (!isPlainObject(input)) {
    return { valid: false, issues: [{ code: "SCHEMA_TYPE_ERROR", message: "UncertainQuantity must be an object." }] };
  }
  if (input.schema_version !== "0.4.0") {
    issues.push({
      code: "UNSUPPORTED_SCHEMA_VERSION",
      message: `Unsupported uncertain_quantity schema_version '${String(input.schema_version)}'.`,
      path: "schema_version",
    });
  }
  const nom = validateQuantityContract(input.nominal);
  if (!nom.valid) {
    issues.push(...nom.issues);
  }
  if (!isPlainObject(input.standard_uncertainty) || !isFiniteNumber(input.standard_uncertainty.value) || input.standard_uncertainty.value < 0) {
    issues.push({
      code: "INVALID_UNCERTAINTY",
      message: "standard_uncertainty.value must be a finite non-negative number.",
      path: "standard_uncertainty.value",
    });
  }
  return issues.length === 0
    ? { valid: true, data: input as unknown as UncertainQuantity, issues: [] }
    : { valid: false, issues };
}

export function validateEnvelopeContract(input: unknown): TsValidationResult<EngineeringEnvelope> {
  const issues: TsValidationIssue[] = [];
  if (!isPlainObject(input)) {
    return { valid: false, issues: [{ code: "SCHEMA_TYPE_ERROR", message: "Envelope must be an object." }] };
  }
  if (input.envelope_version !== "0.5.0") {
    issues.push({
      code: "UNSUPPORTED_SCHEMA_VERSION",
      message: `Unsupported envelope_version '${String(input.envelope_version)}'.`,
      path: "envelope_version",
    });
  }
  if (typeof input.payload_schema_id !== "string" || typeof input.payload_schema_version !== "string") {
    issues.push({ code: "MISSING_PAYLOAD_SCHEMA", message: "payload_schema_id and payload_schema_version are required." });
  }
  if (!isPlainObject(input.payload)) {
    issues.push({ code: "INVALID_PAYLOAD", message: "payload must be an object.", path: "payload" });
  }
  return issues.length === 0
    ? { valid: true, data: input as unknown as EngineeringEnvelope, issues: [] }
    : { valid: false, issues };
}
