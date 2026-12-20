import React from "react";

export interface CapabilitiesData {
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
}

export const OverviewWorkspace: React.FC<{
  caps: CapabilitiesData | null;
  connected: boolean;
  onNavigate: (tab: string) => void;
}> = ({ caps, connected, onNavigate }) => {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="esl-panel p-3">
          <div className="text-xs text-slate-400">ESL Backend</div>
          <div className="mt-1 font-mono text-lg font-semibold text-cyan-300">
            {connected ? `v${caps?.version ?? "0.6.0"} (Online)` : "Disconnected"}
          </div>
        </div>
        <div className="esl-panel p-3">
          <div className="text-xs text-slate-400">Quantity Kinds</div>
          <div className="mt-1 font-mono text-lg font-semibold text-slate-100">
            {caps?.quantity_kinds_count ?? "—"}
          </div>
        </div>
        <div className="esl-panel p-3">
          <div className="text-xs text-slate-400">Registered Schemas</div>
          <div className="mt-1 font-mono text-lg font-semibold text-slate-100">
            {caps?.schemas_count ?? "—"}
          </div>
        </div>
        <div className="esl-panel p-3">
          <div className="text-xs text-slate-400">Catalog Operations</div>
          <div className="mt-1 font-mono text-lg font-semibold text-slate-100">
            {caps?.catalog_operations_count ?? "—"}
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="esl-panel p-4 space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Engineering Domains & Schemas</h2>
          <div className="flex flex-wrap gap-1.5">
            {(caps?.domains ?? []).map((d) => (
              <span key={d} className="rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-xs text-cyan-300">
                {d}
              </span>
            ))}
          </div>
          <div className="pt-2 text-xs text-slate-400">
            Schema Versions:{" "}
            <span className="font-mono text-slate-200">{(caps?.schema_versions ?? []).join(", ")}</span>
          </div>
          <div className="text-xs text-slate-400">
            Validation Profiles:{" "}
            <span className="font-mono text-slate-200">{(caps?.validation_profiles ?? []).join(", ")}</span>
          </div>
        </div>

        <div className="esl-panel p-4 space-y-2">
          <h2 className="text-sm font-semibold text-slate-200">Quick Reference Workflows</h2>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <button type="button" className="esl-btn-secondary" onClick={() => onNavigate("quantity")}>
              Quantity & Temp Lab
            </button>
            <button type="button" className="esl-btn-secondary" onClick={() => onNavigate("spatial")}>
              3D Spatial & Tensors
            </button>
            <button type="button" className="esl-btn-secondary" onClick={() => onNavigate("materials")}>
              Material Consistency
            </button>
            <button type="button" className="esl-btn-secondary" onClick={() => onNavigate("uncertainty")}>
              Uncertainty & Monte Carlo
            </button>
            <button type="button" className="esl-btn-secondary" onClick={() => onNavigate("symbolic")}>
              Symbolic & Buckingham Pi
            </button>
            <button type="button" className="esl-btn-secondary" onClick={() => onNavigate("sim")}>
              Simulation & Provenance
            </button>
          </div>
        </div>
      </div>

      <div className="esl-panel p-4 space-y-2">
        <h2 className="text-sm font-semibold text-slate-200">Registered Adapters & Explicit Limitations</h2>
        <div className="grid gap-2 md:grid-cols-3">
          {(caps?.adapters ?? []).map((a) => (
            <div key={a.adapter_id} className="min-w-0 rounded border border-[#2a313c] bg-[#0d1117] p-2.5 text-xs">
              <div className="break-all font-mono font-semibold text-cyan-300">{a.adapter_id}</div>
              <div className="text-slate-300">{a.application_name}</div>
              <div className="mt-1 text-slate-500">
                {a.is_live_integration ? "Live Integration" : "Interchange Contract Only"}
              </div>
            </div>
          ))}
        </div>
        <ul className="list-disc pl-5 pt-2 text-xs text-amber-300/90 space-y-1">
          {(caps?.limitations ?? []).map((lim) => (
            <li key={lim}>{lim}</li>
          ))}
        </ul>
      </div>
    </div>
  );
};
