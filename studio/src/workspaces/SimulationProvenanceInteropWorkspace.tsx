import React, { useState } from "react";
import { EslApiClient } from "../api/client.ts";

export const SimulationProvenanceInteropWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [simRes, setSimRes] = useState<Record<string, unknown> | null>(null);
  const [provRes, setProvRes] = useState<{
    graph: { nodes: Array<{ node_id: string; label: string; source_kind: string }>; edges: Array<{ parent_id: string; child_id: string; operation: string }> };
    ancestors: Record<string, string[]>;
  } | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  const [csvText, setCsvText] = useState("span_mm,mach\n3530,0.82\n4000,0.85\n");
  const [csvRes, setCsvRes] = useState<Record<string, unknown> | null>(null);
  const [schemas, setSchemas] = useState<Array<{ schema_id: string; version: string }>>([]);

  const runSim = async () => {
    const res = await client.validateSimulation({
      schema_version: "0.4.0",
      simulation_id: "cfd-studio-demo",
      domain: "cfd",
      solver: { solver_name: "SteadyFVM", solver_version: "2.0", steady_state: true },
      mesh: { spatial_dimension: 3, cell_count: 250000, length_unit: "meter" },
      numerical_method: { discretization_scheme: "2nd-order upwind" },
      convergence: { residual_tolerance: 1e-6, reported_converged: true, max_iterations: 1000 },
      reference_frame: "global",
    });
    setSimRes(res as unknown as Record<string, unknown>);
  };

  const runProv = async () => {
    const res = await client.inspectProvenance({
      schema_version: "0.4.0",
      nodes: [
        { node_id: "rho", label: "Density", source_kind: "measurement" },
        { node_id: "V", label: "Velocity", source_kind: "measurement" },
        { node_id: "q", label: "Dynamic Pressure", source_kind: "derived" },
      ],
      edges: [
        { parent_id: "rho", child_id: "q", operation: "0.5 * rho * V^2" },
        { parent_id: "V", child_id: "q", operation: "0.5 * rho * V^2" },
      ],
    });
    setProvRes(res);
    setSelectedNode("q");
  };

  const runCsv = async () => {
    const res = await client.importCsv({
      raw_csv: csvText,
      dataset_id_prefix: "studio",
      columns: [
        { column_name: "span_mm", field_name: "span", unit: "mm", quantity_kind: "length" },
        { column_name: "mach", field_name: "mach", unit: "dimensionless", quantity_kind: "mach_number" },
      ],
    });
    setCsvRes(res as unknown as Record<string, unknown>);
    setSchemas(await client.listSchemas());
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <div className="esl-panel p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">Simulation Metadata Inspector</h2>
          <button type="button" className="esl-btn" onClick={runSim}>
            Validate CFD Simulation Metadata
          </button>
          {simRes && (
            <pre className="max-h-56 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-3 text-xs text-slate-300">
              {JSON.stringify(simRes, null, 2)}
            </pre>
          )}
        </div>

        <div className="esl-panel p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">Provenance DAG Explorer</h2>
          <button type="button" className="esl-btn" onClick={runProv}>
            Load Sample ProvenanceGraph
          </button>
          {provRes && (
            <div className="space-y-2">
              <div className="flex gap-2">
                {provRes.graph.nodes.map((n) => (
                  <button
                    key={n.node_id}
                    type="button"
                    onClick={() => setSelectedNode(n.node_id)}
                    className={`rounded border px-3 py-1.5 font-mono text-xs ${
                      selectedNode === n.node_id
                        ? "border-cyan-400 bg-cyan-500/20 text-cyan-200"
                        : "border-[#2a313c] bg-[#0d1117] text-slate-300"
                    }`}
                  >
                    {n.node_id} ({n.source_kind})
                  </button>
                ))}
              </div>
              {selectedNode && (
                <div className="rounded border border-[#2a313c] bg-[#0d1117] p-2.5 font-mono text-xs text-slate-300">
                  Ancestors of <span className="text-cyan-300">{selectedNode}</span>:{" "}
                  {provRes.ancestors[selectedNode]?.length ? provRes.ancestors[selectedNode].join(", ") : "None (root input)"}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="esl-panel p-4 space-y-3">
        <h2 className="text-sm font-semibold text-slate-200">Interoperability Workbench (CSV Import & Schema Registry)</h2>
        <textarea
          rows={3}
          className="esl-input w-full font-mono"
          value={csvText}
          onChange={(e) => setCsvText(e.target.value)}
          aria-label="CSV input"
        />
        <button type="button" className="esl-btn" onClick={runCsv}>
          Import CSV & Load Schemas
        </button>
        {csvRes && (
          <div className="grid gap-3 md:grid-cols-2">
            <pre className="max-h-48 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-2.5 text-xs text-slate-300">
              {JSON.stringify(csvRes, null, 2)}
            </pre>
            <div className="max-h-48 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-2.5 font-mono text-xs text-slate-300">
              <div className="mb-1 text-slate-400">Exported Schemas ({schemas.length}):</div>
              {schemas.map((s) => (
                <div key={`${s.schema_id}@${s.version}`}>
                  {s.schema_id}@{s.version}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
