import React, { useState } from "react";
import { EslApiClient } from "../api/client.ts";
import { DimensionBars } from "../components/ScientificCharts.tsx";

export const QuantityAndCompatibilityWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [val, setVal] = useState("3530");
  const [fromUnit, setFromUnit] = useState("mm");
  const [toUnit, setToUnit] = useState("m");
  const [kind, setKind] = useState("length");
  const [convResult, setConvResult] = useState<Record<string, unknown> | null>(null);
  const [convStale, setConvStale] = useState(false);
  const [convError, setConvError] = useState<string | null>(null);

  // Comparison & arithmetic state
  const [leftVal, setLeftVal] = useState("100");
  const [leftUnit, setLeftUnit] = useState("N*m");
  const [leftKind, setLeftKind] = useState("torque");
  const [rightVal, setRightVal] = useState("100");
  const [rightUnit, setRightUnit] = useState("J");
  const [rightKind, setRightKind] = useState("energy");
  const [compResult, setCompResult] = useState<Record<string, unknown> | null>(null);
  const [compError, setCompError] = useState<string | null>(null);

  const runConvert = async () => {
    setConvError(null);
    try {
      const res = await client.convertQuantity({
        value: Number(val),
        from_unit: fromUnit,
        to_unit: toUnit,
        kind: kind || null,
      });
      setConvResult(res as unknown as Record<string, unknown>);
      setConvStale(false);
    } catch (err) {
      setConvResult(null);
      setConvError(err instanceof Error ? err.message : String(err));
    }
  };

  const runCompare = async (op?: "add" | "subtract" | "multiply" | "divide") => {
    setCompError(null);
    try {
      if (op) {
        const res = await client.quantityArithmetic({
          left: { value: Number(leftVal), unit: leftUnit, kind: leftKind || null },
          right: { value: Number(rightVal), unit: rightUnit, kind: rightKind || null },
          operation: op,
        });
        setCompResult(res as unknown as Record<string, unknown>);
      } else {
        const res = await client.compareQuantities({
          left: { value: Number(leftVal), unit: leftUnit, kind: leftKind || null },
          right: { value: Number(rightVal), unit: rightUnit, kind: rightKind || null },
        });
        setCompResult(res as unknown as Record<string, unknown>);
      }
    } catch (err) {
      setCompResult(null);
      setCompError(err instanceof Error ? err.message : String(err));
    }
  };

  const convertedObj = convResult?.converted as
    | { value?: number; unit?: string; dimension?: Record<string, string>; provenance?: unknown }
    | undefined;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="esl-panel min-w-0 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200">Quantity Laboratory</h2>
          <div className="flex gap-1.5">
            <button
              type="button"
              className="esl-btn-secondary text-xs"
              onClick={() => {
                setVal("3530");
                setFromUnit("mm");
                setToUnit("m");
                setKind("length");
              }}
            >
              3530 mm → m
            </button>
            <button
              type="button"
              className="esl-btn-secondary text-xs"
              onClick={() => {
                setVal("25");
                setFromUnit("degC");
                setToUnit("K");
                setKind("thermodynamic_temperature");
              }}
            >
              25 °C → K
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs text-slate-400">
            Value
            <input className="esl-input mt-1 w-full font-mono" value={val} onChange={(e) => { setVal(e.target.value); if (convResult) setConvStale(true); }} />
          </label>
          <label className="text-xs text-slate-400">
            Quantity Kind
            <input className="esl-input mt-1 w-full font-mono" value={kind} onChange={(e) => { setKind(e.target.value); if (convResult) setConvStale(true); }} />
          </label>
          <label className="text-xs text-slate-400">
            From Unit
            <input className="esl-input mt-1 w-full font-mono" value={fromUnit} onChange={(e) => { setFromUnit(e.target.value); if (convResult) setConvStale(true); }} />
          </label>
          <label className="text-xs text-slate-400">
            To Unit
            <input className="esl-input mt-1 w-full font-mono" value={toUnit} onChange={(e) => { setToUnit(e.target.value); if (convResult) setConvStale(true); }} />
          </label>
        </div>

        <button type="button" className="esl-btn" onClick={runConvert}>
          Convert & Validate
        </button>

        {convError && (
          <div role="alert" className="rounded border border-rose-500/50 bg-rose-500/10 p-2.5 text-xs text-rose-200">
            {convError}
          </div>
        )}

        {convertedObj && (
          <div className="space-y-3 rounded border border-[#2a313c] bg-[#0d1117] p-3">
            {convStale && (
              <div className="text-xs text-amber-300">Stale result — inputs changed; re-run conversion to update.</div>
            )}
            <div className="font-mono text-base text-cyan-300">
              {convertedObj.value} {convertedObj.unit}
            </div>
            {convertedObj.dimension && <DimensionBars dimension={convertedObj.dimension} />}
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words text-[11px] text-slate-400">
              {JSON.stringify(convResult, null, 2)}
            </pre>
          </div>
        )}
      </div>

      <div className="esl-panel min-w-0 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-200">Compatibility & Semantic Arithmetic</h2>
          <button
            type="button"
            className="esl-btn-secondary text-xs"
            onClick={() => {
              setLeftVal("100");
              setLeftUnit("N*m");
              setLeftKind("torque");
              setRightVal("100");
              setRightUnit("J");
              setRightKind("energy");
            }}
          >
            Torque vs Energy
          </button>
        </div>

        <div className="grid grid-cols-3 gap-2">
          <input className="esl-input font-mono" value={leftVal} onChange={(e) => setLeftVal(e.target.value)} aria-label="Left value" />
          <input className="esl-input font-mono" value={leftUnit} onChange={(e) => setLeftUnit(e.target.value)} aria-label="Left unit" />
          <input className="esl-input font-mono" value={leftKind} onChange={(e) => setLeftKind(e.target.value)} aria-label="Left kind" />
          <input className="esl-input font-mono" value={rightVal} onChange={(e) => setRightVal(e.target.value)} aria-label="Right value" />
          <input className="esl-input font-mono" value={rightUnit} onChange={(e) => setRightUnit(e.target.value)} aria-label="Right unit" />
          <input className="esl-input font-mono" value={rightKind} onChange={(e) => setRightKind(e.target.value)} aria-label="Right kind" />
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" className="esl-btn" onClick={() => runCompare()}>
            Assess Compatibility
          </button>
          <button type="button" className="esl-btn-secondary" onClick={() => runCompare("add")}>
            Add (A + B)
          </button>
          <button type="button" className="esl-btn-secondary" onClick={() => runCompare("subtract")}>
            Subtract (A - B)
          </button>
        </div>

        {compError && (
          <div role="alert" className="rounded border border-rose-500/50 bg-rose-500/10 p-2.5 text-xs text-rose-200">
            Rejected by ESL: {compError}
          </div>
        )}

        {compResult && (
          <pre className="max-h-60 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
            {JSON.stringify(compResult, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};
