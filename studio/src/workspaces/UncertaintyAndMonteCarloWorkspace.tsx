import React, { useState } from "react";
import { EslApiClient } from "../api/client.ts";
import { MatrixHeatmap, TornadoChart } from "../components/ScientificCharts.tsx";

export const UncertaintyAndMonteCarloWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [modelId, setModelId] = useState("aerodynamic_lift");
  const [vStd, setVStd] = useState("2.0");
  const [numSamples, setNumSamples] = useState("2000");
  const [seed, setSeed] = useState("42");

  const [foRes, setFoRes] = useState<{
    output: { nominal: { value: number; unit: string }; standard_uncertainty: { value: number; unit: string } };
    budget: {
      entries: Array<{
        variable_name: string;
        sensitivity_coefficient: number;
        input_standard_uncertainty: number;
        variance_contribution: number | null;
      }>;
    };
  } | null>(null);
  const [mcRes, setMcRes] = useState<Record<string, unknown> | null>(null);
  const [propErr, setPropErr] = useState<string | null>(null);

  const [covMatrixText, setCovMatrixText] = useState("[[9.0, 6.0], [6.0, 16.0]]");
  const [covRes, setCovRes] = useState<{
    covariance: { matrix: number[][] };
    correlation: { matrix: number[][] };
    eigenvalues: number[];
  } | null>(null);
  const [covErr, setCovErr] = useState<string | null>(null);

  const buildModelInputs = () => {
    if (modelId === "linear_sum") {
      return {
        x1: { value: 10, unit: "m", kind: "length", std: 3, distribution_type: "normal", parameters: { mean: 10, std: 3 } },
        x2: { value: 20, unit: "m", kind: "length", std: 4, distribution_type: "normal", parameters: { mean: 20, std: 4 } },
      };
    }
    if (modelId === "nonlinear_square") {
      return {
        x: { value: 0, unit: "m", kind: "length", std: Number(vStd), distribution_type: "normal", parameters: { mean: 0, std: Number(vStd) } },
      };
    }
    return {
      rho: { value: 1.225, unit: "kg/m^3", kind: "density", std: 0 },
      V: {
        value: 50,
        unit: "m/s",
        kind: "flight_velocity",
        std: Number(vStd),
        distribution_type: "normal",
        parameters: { mean: 50, std: Number(vStd) },
      },
      S: { value: 10, unit: "m^2", kind: "area", std: 0 },
      CL: { value: 0.8, unit: "dimensionless", kind: "lift_coefficient", std: 0 },
    };
  };

  const runPropagation = async () => {
    setPropErr(null);
    try {
      const inputs = buildModelInputs();
      const fo = await client.propagateUncertainty({ model_id: modelId, inputs });
      setFoRes(fo);
      const mc = await client.runMonteCarlo({
        model_id: modelId,
        inputs,
        num_samples: Number(numSamples),
        seed: Number(seed),
      });
      setMcRes(mc as unknown as Record<string, unknown>);
    } catch (err) {
      setPropErr(err instanceof Error ? err.message : String(err));
    }
  };

  const runCovariance = async () => {
    setCovErr(null);
    try {
      const parsed = JSON.parse(covMatrixText);
      const res = await client.validateCovariance({
        mode: "covariance",
        variable_names: ["x1", "x2"],
        units: ["m", "m"],
        matrix: parsed,
      });
      setCovRes(res);
    } catch (err) {
      setCovRes(null);
      setCovErr(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="esl-panel min-w-0 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">Sensitivity & Monte Carlo Laboratory</h2>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-slate-400">
              Predefined Model
              <select className="esl-input mt-1 w-full" value={modelId} onChange={(e) => setModelId(e.target.value)}>
                <option value="aerodynamic_lift">Aerodynamic Lift (12250 N)</option>
                <option value="linear_sum">Linear Sum (x1 + x2, u=3,4 → 5)</option>
                <option value="nonlinear_square">Nonlinear Y = X² (μ=0 limitation)</option>
              </select>
            </label>
            <label className="text-xs text-slate-400">
              Primary Input σ
              <input className="esl-input mt-1 w-full font-mono" value={vStd} onChange={(e) => setVStd(e.target.value)} />
            </label>
            <label className="text-xs text-slate-400">
              MC Samples (≤ 50,000)
              <input className="esl-input mt-1 w-full font-mono" value={numSamples} onChange={(e) => setNumSamples(e.target.value)} />
            </label>
            <label className="text-xs text-slate-400">
              Random Seed
              <input className="esl-input mt-1 w-full font-mono" value={seed} onChange={(e) => setSeed(e.target.value)} />
            </label>
          </div>
          <button type="button" className="esl-btn" onClick={runPropagation}>
            Propagate First-Order + Monte Carlo
          </button>
          {propErr && (
            <div role="alert" className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-200">
              {propErr}
            </div>
          )}

          {foRes && (
            <div className="space-y-3 rounded border border-[#2a313c] bg-[#0d1117] p-3">
              <div className="font-mono text-sm text-cyan-300">
                First-Order: {foRes.output.nominal.value.toPrecision(6)} {foRes.output.nominal.unit} ±{" "}
                {foRes.output.standard_uncertainty.value.toPrecision(6)} {foRes.output.standard_uncertainty.unit}
              </div>
              <TornadoChart
                entries={foRes.budget.entries.map((e) => ({
                  name: e.variable_name,
                  value: e.variance_contribution ?? Math.abs(e.sensitivity_coefficient * e.input_standard_uncertainty),
                }))}
                unit={`${foRes.output.nominal.unit}²`}
              />
            </div>
          )}
        </div>

        <div className="esl-panel min-w-0 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">Monte Carlo Empirical Summary</h2>
          <p className="text-xs text-slate-400">
            Empirical quantiles [0.025, 0.975] represent sample coverage, not parametric confidence intervals.
          </p>
          <pre className="max-h-72 max-w-full overflow-auto whitespace-pre-wrap break-words rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
            {mcRes ? JSON.stringify(mcRes, null, 2) : "Run propagation to view seeded Monte Carlo statistics."}
          </pre>
        </div>
      </div>

      <div className="esl-panel p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200">Covariance & Correlation Matrix Studio</h2>
          <div className="flex gap-2">
            <button type="button" className="esl-btn-secondary text-xs" onClick={() => setCovMatrixText("[[9.0, 6.0], [6.0, 16.0]]")}>
              Valid ρ=0.5
            </button>
            <button type="button" className="esl-btn-secondary text-xs" onClick={() => setCovMatrixText("[[1.0, 2.0], [2.0, 1.0]]")}>
              Invalid Non-PSD
            </button>
          </div>
        </div>
        <div className="flex gap-2">
          <input className="esl-input flex-1 font-mono" value={covMatrixText} onChange={(e) => setCovMatrixText(e.target.value)} aria-label="Covariance matrix JSON" />
          <button type="button" className="esl-btn" onClick={runCovariance}>
            Validate Matrix
          </button>
        </div>
        {covErr && (
          <div role="alert" className="rounded border border-rose-500/50 bg-rose-500/10 p-2 text-xs text-rose-200">
            Rejected: {covErr}
          </div>
        )}
        {covRes && (
          <div className="grid gap-4 md:grid-cols-3">
            <MatrixHeatmap matrix={covRes.covariance.matrix} labels={["x1", "x2"]} title="Covariance (m²)" />
            <MatrixHeatmap matrix={covRes.correlation.matrix} labels={["x1", "x2"]} title="Correlation" />
            <div className="rounded border border-[#2a313c] bg-[#0d1117] p-3 font-mono text-xs">
              <div className="text-slate-400">Eigenvalues (PSD ≥ 0):</div>
              <div className="mt-1 text-cyan-300">{covRes.eigenvalues.map((e) => e.toFixed(6)).join(", ")}</div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
