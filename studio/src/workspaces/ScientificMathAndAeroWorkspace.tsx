import React, { useState } from "react";
import { EslApiClient } from "../api/client.ts";

export const ScientificMathAndAeroWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [altM, setAltM] = useState("10000");
  const [velMs, setVelMs] = useState("250");
  const [isaRes, setIsaRes] = useState<Awaited<ReturnType<EslApiClient["computeAerospaceIsa"]>> | null>(null);
  const [isaErr, setIsaErr] = useState<string | null>(null);

  const [matText, setMatText] = useState("[[4, 1], [1, 3]]");
  const [rhsText, setRhsText] = useState("[1, 2]");
  const [decomp, setDecomp] = useState<"lu" | "qr" | "svd" | "cholesky">("lu");
  const [solveRes, setSolveRes] = useState<Awaited<ReturnType<EslApiClient["solveLinearSystem"]>> | null>(null);
  const [solveErr, setSolveErr] = useState<string | null>(null);

  const runIsa = async () => {
    setIsaErr(null);
    try {
      const res = await client.computeAerospaceIsa({
        altitude: Number(altM),
        altitude_unit: "m",
        velocity: Number(velMs),
        velocity_unit: "m/s",
        ref_length: 2.0,
        ref_area: 20.0,
        lift: 50000,
        drag: 4000,
      });
      setIsaRes(res);
    } catch (err) {
      setIsaErr(err instanceof Error ? err.message : String(err));
    }
  };

  const runSolve = async () => {
    setSolveErr(null);
    try {
      const res = await client.solveLinearSystem({
        matrix: JSON.parse(matText) as number[][],
        rhs: JSON.parse(rhsText) as number[],
        decomposition: decomp,
      });
      setSolveRes(res);
    } catch (err) {
      setSolveErr(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="esl-panel min-w-0 p-4 space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">ISA Atmosphere & Flight Regime (v0.8.0)</h2>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-slate-400">
            Altitude (m)
            <input className="esl-input mt-1 w-full font-mono" value={altM} onChange={(e) => setAltM(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            True Airspeed (m/s)
            <input className="esl-input mt-1 w-full font-mono" value={velMs} onChange={(e) => setVelMs(e.target.value)} />
          </label>
        </div>
        <button type="button" className="esl-btn" onClick={runIsa}>
          Compute ISA & Aerodynamics
        </button>
        {isaErr && <div role="alert" className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-200">{isaErr}</div>}
        {isaRes && (
          <div className="space-y-2 rounded border border-[#2a313c] bg-[#0d1117] p-3 font-mono text-xs">
            <div className="text-cyan-300">
              {isaRes.atmosphere.layer_name} — T={isaRes.atmosphere.temperature_k.toFixed(2)} K, P={isaRes.atmosphere.pressure_pa.toFixed(1)} Pa, ρ={isaRes.atmosphere.density_kg_m3.toFixed(4)} kg/m³
            </div>
            <div className="text-slate-300">
              M={isaRes.mach.toFixed(4)}, q={isaRes.dynamic_pressure_pa.toFixed(1)} Pa, Re={isaRes.reynolds_number.toExponential(3)}
            </div>
            {isaRes.coefficients && (
              <div className="text-emerald-300">
                CL={isaRes.coefficients.lift_coefficient?.toFixed(4)}, CD={isaRes.coefficients.drag_coefficient?.toFixed(4)}, L/D={isaRes.coefficients.lift_to_drag?.toFixed(2)}
              </div>
            )}
            <svg viewBox="0 0 280 90" className="w-full rounded bg-[#161b22] p-1" aria-label="ISA Density Profile">
              <polyline
                fill="none"
                stroke="#22d3ee"
                strokeWidth="2"
                points={isaRes.profile
                  .map((p) => {
                    const x = 15 + (p.altitude_m / 20000) * 250;
                    const y = 80 - (p.density_kg_m3 / 1.225) * 70;
                    return `${x.toFixed(1)},${y.toFixed(1)}`;
                  })
                  .join(" ")}
              />
            </svg>
          </div>
        )}
      </div>

      <div className="esl-panel min-w-0 p-4 space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">Linear Solver & Conditioning Diagnostics</h2>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-slate-400">
            Matrix A
            <input className="esl-input mt-1 w-full font-mono" value={matText} onChange={(e) => setMatText(e.target.value)} />
          </label>
          <label className="text-xs text-slate-400">
            RHS b
            <input className="esl-input mt-1 w-full font-mono" value={rhsText} onChange={(e) => setRhsText(e.target.value)} />
          </label>
        </div>
        <label className="block text-xs text-slate-400">
          Decomposition
          <select className="esl-input mt-1 w-full" value={decomp} onChange={(e) => setDecomp(e.target.value as "lu" | "qr" | "svd" | "cholesky")}>
            <option value="lu">LU (SciPy)</option>
            <option value="qr">QR (SciPy)</option>
            <option value="svd">SVD (SciPy)</option>
            <option value="cholesky">Cholesky (SPD)</option>
          </select>
        </label>
        <button type="button" className="esl-btn" onClick={runSolve}>
          Solve & Diagnose Conditioning
        </button>
        {solveErr && <div role="alert" className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-200">{solveErr}</div>}
        {solveRes && (
          <div className="space-y-1 rounded border border-[#2a313c] bg-[#0d1117] p-3 font-mono text-xs">
            <div className="text-cyan-300">x = [{solveRes.solve.solution.map((v) => v.toFixed(6)).join(", ")}]</div>
            <div className="text-slate-300">
              κ₂ = {solveRes.solve.diagnostics.condition_number_2.toExponential(2)} | ‖Ax-b‖₂ = {solveRes.solve.diagnostics.residual_norm_2.toExponential(2)}
            </div>
            <div className="text-slate-400">
              Digit loss ≈ {solveRes.solve.diagnostics.estimated_precision_loss_digits.toFixed(2)} | {solveRes.decomposition.method.toUpperCase()} recon err = {solveRes.decomposition.reconstruction_error.toExponential(2)}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
