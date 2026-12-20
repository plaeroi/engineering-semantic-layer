import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import test from "node:test";
import {
  validateDatasetContract,
  validateEnvelopeContract,
  validateQuantityContract,
  validateUncertainQuantityContract,
  validateVectorContract,
} from "../src/index.ts";

const fixturesDir = resolve(import.meta.dirname, "../../../tests/fixtures/cross_language");

function loadFixture(name: string): unknown {
  return JSON.parse(readFileSync(resolve(fixturesDir, name), "utf-8"));
}

test("Python-generated Quantity fixture validates cleanly in TypeScript", () => {
  const payload = loadFixture("quantity.json");
  const res = validateQuantityContract(payload);
  assert.equal(res.valid, true);
  assert.ok(Math.abs((res.data?.value ?? 0) - 3.53) < 1e-12);
  assert.equal(res.data?.unit, "meter");
  assert.equal(res.data?.provenance.original_value, 3530.0);
});

test("Python-generated Dataset, Vector, UncertainQuantity, and Envelope fixtures validate cleanly", () => {
  assert.equal(validateDatasetContract(loadFixture("dataset.json")).valid, true);
  assert.equal(validateVectorContract(loadFixture("vector.json")).valid, true);
  assert.equal(validateUncertainQuantityContract(loadFixture("uncertain_quantity.json")).valid, true);
  assert.equal(validateEnvelopeContract(loadFixture("envelope.json")).valid, true);
});

test("TypeScript validators reject unsupported schema versions, unknown fields, and invalid numbers", () => {
  const q = loadFixture("quantity.json") as Record<string, unknown>;
  assert.equal(validateQuantityContract({ ...q, schema_version: "9.9.9" }).valid, false);
  assert.equal(validateQuantityContract({ ...q, unexpected: 123 }).valid, false);
  assert.equal(validateQuantityContract({ ...q, value: null }).valid, false);
});
