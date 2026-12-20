import React, { useState } from "react";
import { EslApiClient } from "../api/client.ts";

export const MaterialsAndBoundaryWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [eGpa, setEGpa] = useState("210");
  const [nu, setNu] = useState("0.3");
  const [gGpa, setGGpa] = useState("80.76923077");
  const [kGpa, setKGpa] = useState("175");
  const [matReport, setMatReport] = useState<Record<string, unknown> | null>(null);

  const [bcCategory, setBcCategory] = useState("static_pressure");
  const [bcVal, setBcVal] = useState("101325");
  const [bcUnit, setBcUnit] = useState("Pa");
  const [bcKind, setBcKind] = useState("static_pressure");
  const [bcReport, setBcReport] = useState<Record<string, unknown> | null>(null);

  const runMaterial = async () => {
    const mkProp = (id: string, value: number, unit: string, kind: string) => ({
      property_id: id,
      constitutive_model: "linear_isotropic_elastic",
      quantity: {
        schema_version: "0.1.0",
        value,
        unit,
        dimension: kind === "poissons_ratio" ? { M: "0", L: "0", T: "0", I: "0", Theta: "0", N: "0", J: "0" } : { M: "1", L: "-1", T: "-2", I: "0", Theta: "0", N: "0", J: "0" },
        quantity_kind: kind,
        provenance: { source_kind: "user_input", original_value: value, original_unit: unit, history: [] },
      },
    });
    const res = await client.validateMaterial({
      schema_version: "0.2.0",
      material: {
        material_id: "illustrative-steel",
        name: "Illustrative Isotropic Steel",
        constitutive_model: "linear_isotropic_elastic",
      },
      properties: {
        youngs_modulus: mkProp("E", Number(eGpa), "gigapascal", "youngs_modulus"),
        poissons_ratio: mkProp("nu", Number(nu), "dimensionless", "poissons_ratio"),
        shear_modulus: mkProp("G", Number(gGpa), "gigapascal", "shear_modulus"),
        bulk_modulus: mkProp("K", Number(kGpa), "gigapascal", "bulk_modulus"),
      },
    });
    setMatReport(res.report as unknown as Record<string, unknown>);
  };

  const runBc = async () => {
    const res = await client.validateBoundaryCondition({
      schema_version: "0.2.0",
      bc_id: "studio-bc-01",
      category: bcCategory,
      domain: "fluid_mechanics",
      region_id: "inlet_or_outlet",
      quantity: {
        schema_version: "0.1.0",
        value: Number(bcVal),
        unit: bcUnit,
        dimension: bcUnit === "Pa" ? { M: "1", L: "-1", T: "-2", I: "0", Theta: "0", N: "0", J: "0" } : { M: "0", L: "1", T: "-1", I: "0", Theta: "0", N: "0", J: "0" },
        quantity_kind: bcKind,
        provenance: { source_kind: "user_input", original_value: Number(bcVal), original_unit: bcUnit, history: [] },
      },
    });
    setBcReport(res as unknown as Record<string, unknown>);
  };

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="esl-panel p-4 space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">Material Intelligence (Isotropic Consistency)</h2>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-slate-400">
            Young&apos;s Modulus E (GPa)
            <input className="esl-input mt-1 w-full font-mono" value={eGpa} onChange={(e) => setEGpa(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            Poisson&apos;s Ratio ν
            <input className="esl-input mt-1 w-full font-mono" value={nu} onChange={(e) => setNu(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            Shear Modulus G (GPa)
            <input className="esl-input mt-1 w-full font-mono" value={gGpa} onChange={(e) => setGGpa(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            Bulk Modulus K (GPa)
            <input className="esl-input mt-1 w-full font-mono" value={kGpa} onChange={(e) => setKGpa(e.target.value)} />
          </label>
        </div>
        <button type="button" className="esl-btn" onClick={runMaterial}>
          Validate Material Consistency
        </button>
        {matReport && (
          <pre className="max-h-56 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
            {JSON.stringify(matReport, null, 2)}
          </pre>
        )}
      </div>

      <div className="esl-panel p-4 space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">Boundary-Condition Workbench</h2>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-slate-400">
            Category
            <select className="esl-input mt-1 w-full" value={bcCategory} onChange={(e) => setBcCategory(e.target.value)}>
              <option value="static_pressure">static_pressure</option>
              <option value="velocity_inlet">velocity_inlet</option>
              <option value="fixed_temperature">fixed_temperature</option>
              <option value="heat_flux">heat_flux</option>
            </select>
          </label>
          <label className="text-xs text-slate-400">
            Quantity Kind
            <input className="esl-input mt-1 w-full font-mono" value={bcKind} onChange={(e) => setBcKind(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            Value
            <input className="esl-input mt-1 w-full font-mono" value={bcVal} onChange={(e) => setBcVal(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            Unit
            <input className="esl-input mt-1 w-full font-mono" value={bcUnit} onChange={(e) => setBcUnit(e.target.value)} />
          </label>
        </div>
        <button type="button" className="esl-btn" onClick={runBc}>
          Validate Boundary Condition
        </button>
        {bcReport && (
          <pre className="max-h-56 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
            {JSON.stringify(bcReport, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};
