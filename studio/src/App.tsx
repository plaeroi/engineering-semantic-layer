import { Suspense, lazy, useEffect, useState } from "react";
import { EslApiClient } from "./api/client.ts";
import { CapabilitiesData, OverviewWorkspace } from "./workspaces/OverviewWorkspace.tsx";

const QuantityAndCompatibilityWorkspace = lazy(() =>
  import("./workspaces/QuantityAndCompatibilityWorkspace.tsx").then((m) => ({
    default: m.QuantityAndCompatibilityWorkspace,
  }))
);
const SpatialAndTensorWorkspace = lazy(() =>
  import("./workspaces/SpatialAndTensorWorkspace.tsx").then((m) => ({
    default: m.SpatialAndTensorWorkspace,
  }))
);
const MaterialsAndBoundaryWorkspace = lazy(() =>
  import("./workspaces/MaterialsAndBoundaryWorkspace.tsx").then((m) => ({
    default: m.MaterialsAndBoundaryWorkspace,
  }))
);
const UncertaintyAndMonteCarloWorkspace = lazy(() =>
  import("./workspaces/UncertaintyAndMonteCarloWorkspace.tsx").then((m) => ({
    default: m.UncertaintyAndMonteCarloWorkspace,
  }))
);
const SymbolicAndPiWorkspace = lazy(() =>
  import("./workspaces/SymbolicAndPiWorkspace.tsx").then((m) => ({
    default: m.SymbolicAndPiWorkspace,
  }))
);
const SimulationProvenanceInteropWorkspace = lazy(() =>
  import("./workspaces/SimulationProvenanceInteropWorkspace.tsx").then((m) => ({
    default: m.SimulationProvenanceInteropWorkspace,
  }))
);
const ScientificMathAndAeroWorkspace = lazy(() =>
  import("./workspaces/ScientificMathAndAeroWorkspace.tsx").then((m) => ({
    default: m.ScientificMathAndAeroWorkspace,
  }))
);

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "quantity", label: "Quantity & Compatibility" },
  { id: "spatial", label: "3D Spatial & Tensors" },
  { id: "materials", label: "Materials & BCs" },
  { id: "uncertainty", label: "Uncertainty & Monte Carlo" },
  { id: "symbolic", label: "Symbolic & Buckingham Pi" },
  { id: "math_aero", label: "Math, ISA & Diagnostics" },
  { id: "sim", label: "Simulation, Provenance & Interop" },
] as const;

export function App({ apiClient }: { apiClient?: EslApiClient }) {
  const [client] = useState(() => apiClient ?? new EslApiClient());
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [caps, setCaps] = useState<CapabilitiesData | null>(null);
  const [connected, setConnected] = useState(false);
  const [connError, setConnError] = useState<string | null>(null);
  const [lightTheme, setLightTheme] = useState(false);

  const refreshConnection = async () => {
    setConnError(null);
    try {
      const data = await client.capabilities();
      setCaps(data);
      setConnected(true);
    } catch (err) {
      setConnected(false);
      setConnError(err instanceof Error ? err.message : "Backend unreachable");
    }
  };

  useEffect(() => {
    void refreshConnection();
  }, []);

  return (
    <div className={`min-h-screen ${lightTheme ? "light-theme bg-slate-100 text-slate-900" : "bg-[#0d1117] text-slate-100"}`}>
      <header className="flex flex-wrap items-center justify-between border-b border-[#2a313c] bg-[#161b22] px-4 py-2.5">
        <div className="flex items-center gap-3">
          <span className="font-mono text-sm font-bold tracking-wide text-cyan-400">ESL STUDIO</span>
          <span className="rounded bg-[#21262d] px-2 py-0.5 font-mono text-xs text-slate-300">
            {caps ? `v${caps.version}` : "v0.8.0"}
          </span>
          <span className={`text-xs ${connected ? "text-emerald-400" : "text-amber-400"}`}>
            {connected ? "● Backend Connected" : "○ Backend Offline"}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {!connected && (
            <button type="button" className="esl-btn-secondary text-xs" onClick={refreshConnection}>
              Retry Connection
            </button>
          )}
          <button type="button" className="esl-btn-secondary text-xs" onClick={() => setLightTheme((t) => !t)}>
            {lightTheme ? "Dark Theme" : "Light Theme"}
          </button>
        </div>
      </header>

      {connError && (
        <div role="status" className="border-b border-amber-500/40 bg-amber-500/10 px-4 py-2 text-xs text-amber-200">
          Backend disconnected ({connError}). Start with <code className="font-mono">uv run esl-studio --backend-only --no-auth</code> and click Retry.
        </div>
      )}

      <div className="flex flex-col md:flex-row">
        <nav aria-label="Workspaces" className="w-full shrink-0 border-b border-[#2a313c] bg-[#161b22] p-2 md:min-h-[calc(100vh-49px)] md:w-60 md:border-b-0 md:border-r">
          <ul className="space-y-1">
            {TABS.map((t) => (
              <li key={t.id}>
                <button
                  type="button"
                  onClick={() => setActiveTab(t.id)}
                  className={`w-full rounded px-3 py-2 text-left text-xs font-medium transition-colors ${
                    activeTab === t.id
                      ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                      : "text-slate-300 hover:bg-[#21262d]"
                  }`}
                >
                  {t.label}
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <main className="min-w-0 flex-1 overflow-x-hidden p-4 md:p-6">
          <Suspense fallback={<div className="text-xs text-slate-400">Loading workspace...</div>}>
            {activeTab === "overview" && (
              <OverviewWorkspace caps={caps} connected={connected} onNavigate={setActiveTab} />
            )}
            {activeTab === "quantity" && <QuantityAndCompatibilityWorkspace client={client} />}
            {activeTab === "spatial" && <SpatialAndTensorWorkspace client={client} />}
            {activeTab === "materials" && <MaterialsAndBoundaryWorkspace client={client} />}
            {activeTab === "uncertainty" && <UncertaintyAndMonteCarloWorkspace client={client} />}
            {activeTab === "symbolic" && <SymbolicAndPiWorkspace client={client} />}
            {activeTab === "math_aero" && <ScientificMathAndAeroWorkspace client={client} />}
            {activeTab === "sim" && <SimulationProvenanceInteropWorkspace client={client} />}
          </Suspense>
        </main>
      </div>
    </div>
  );
}

export default App;
