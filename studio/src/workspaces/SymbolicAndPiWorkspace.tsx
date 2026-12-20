import React, { useEffect, useRef, useState } from "react";
import katex from "katex";
import { EslApiClient } from "../api/client.ts";

export const SymbolicAndPiWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [equation, setEquation] = useState("L = 0.5 * rho * V**2 * S * CL");
  const [eqRes, setEqRes] = useState<Record<string, unknown> | null>(null);
  const [eqStale, setEqStale] = useState(false);
  const [eqErr, setEqErr] = useState<string | null>(null);
  const [piRes, setPiRes] = useState<Record<string, unknown> | null>(null);
  const [piErr, setPiErr] = useState<string | null>(null);
  const mathRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (mathRef.current) {
      const tex = equation.replace(/\*\*/g, "^").replace(/\*/g, " \\cdot ");
      katex.render(tex, mathRef.current, { throwOnError: false, displayMode: true, trust: false });
    }
  }, [equation]);

  const updateEquation = (next: string) => {
    setEquation(next);
    if (eqRes) setEqStale(true);
  };

  const runSymbolic = async () => {
    setEqErr(null);
    try {
      const res = await client.validateSymbolic({
        equation,
        symbols: {
          L: { M: "1", L: "1", T: "-2" },
          rho: { M: "1", L: "-3" },
          V: { L: "1", T: "-1" },
          S: { L: "2" },
          CL: {},
          P: { M: "1", L: "-1", T: "-2" },
        },
      });
      setEqRes(res as unknown as Record<string, unknown>);
      setEqStale(false);
    } catch (err) {
      setEqErr(err instanceof Error ? err.message : String(err));
    }
  };

  const runBuckingham = async () => {
    setPiErr(null);
    try {
      const res = await client.buckinghamPi({
        variables: [
          { symbol: "rho", dimension: { M: "1", L: "-3" } },
          { symbol: "V", dimension: { L: "1", T: "-1" } },
          { symbol: "L", dimension: { L: "1" } },
          { symbol: "mu", dimension: { M: "1", L: "-1", T: "-1" } },
        ],
        repeating_variables: ["rho", "V", "L"],
      });
      setPiRes(res as unknown as Record<string, unknown>);
    } catch (err) {
      setPiErr(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="esl-panel min-w-0 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-200">Symbolic Mathematics Laboratory</h2>
          <div className="flex gap-1.5">
            <button type="button" className="esl-btn-secondary text-xs" onClick={() => updateEquation("L = 0.5 * rho * V**2 * S * CL")}>
              Lift Eq
            </button>
            <button type="button" className="esl-btn-secondary text-xs" onClick={() => updateEquation("P + V")}>
              Invalid P+V
            </button>
          </div>
        </div>
        <div ref={mathRef} className="overflow-x-auto rounded border border-[#2a313c] bg-[#0d1117] p-3 text-cyan-200" />
        <input className="esl-input w-full font-mono" value={equation} onChange={(e) => updateEquation(e.target.value)} aria-label="Symbolic equation" />
        <button type="button" className="esl-btn" onClick={runSymbolic}>
          Validate Equation Dimensions
        </button>
        {eqErr && <div className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-200">{eqErr}</div>}
        {eqRes && (
          <div className="space-y-1">
            {eqStale && (
              <div className="text-xs text-amber-300">Stale result — equation changed; re-run validation to update.</div>
            )}
            <pre className="max-h-56 overflow-auto whitespace-pre-wrap break-words rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
              {JSON.stringify(eqRes, null, 2)}
            </pre>
          </div>
        )}
      </div>

      <div className="esl-panel min-w-0 p-4 space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">Buckingham Pi Workbench (Exact SymPy)</h2>
        <p className="text-xs text-slate-400">
          Variables: ρ (M L⁻³), V (L T⁻¹), L (L), μ (M L⁻¹ T⁻¹) with repeating basis (ρ, V, L).
        </p>
        <button type="button" className="esl-btn" onClick={runBuckingham}>
          Compute Exact Rational Pi Groups
        </button>
        {piErr && <div className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-200">{piErr}</div>}
        {piRes && (
          <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
            {JSON.stringify(piRes, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};
