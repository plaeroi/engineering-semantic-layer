import React, { useEffect, useState } from "react";
import { EslApiClient } from "../api/client.ts";
import { MatrixHeatmap, MohrsCircleSvg } from "../components/ScientificCharts.tsx";
import { SpatialViewport3D } from "../components/SpatialViewport3D.tsx";

export const SpatialAndTensorWorkspace: React.FC<{ client: EslApiClient }> = ({ client }) => {
  const [vx, setVx] = useState("1");
  const [vy, setVy] = useState("0");
  const [vz, setVz] = useState("0");
  const [angleDeg, setAngleDeg] = useState("90");
  const [category, setCategory] = useState("free_vector");
  const [tx, setTx] = useState("0");
  const [orthographic, setOrthographic] = useState(false);

  const [progress, setProgress] = useState(1);
  const [playing, setPlaying] = useState(false);

  const [spatialRes, setSpatialRes] = useState<{
    original: [number, number, number];
    transformed: [number, number, number];
    quaternion: [number, number, number, number];
    matrix: number[][];
  } | null>(null);
  const [spatialErr, setSpatialErr] = useState<string | null>(null);

  const [orientRes, setOrientRes] = useState<Record<string, unknown> | null>(null);
  const [tensorRes, setTensorRes] = useState<{
    rotated: number[][];
    principal_values: [number, number, number] | null;
    trace: number;
  } | null>(null);

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      setProgress((p) => (p >= 1 ? 0 : Math.min(1, p + 0.03)));
    }, 30);
    return () => clearInterval(id);
  }, [playing]);

  const runTransform = async () => {
    setSpatialErr(null);
    try {
      const res = await client.transformVector({
        components: [Number(vx), Number(vy), Number(vz)],
        unit: "m",
        kind: "length",
        category,
        source_frame: "body",
        target_frame: "global",
        rotation_axis: [0, 0, 1],
        rotation_angle_deg: Number(angleDeg),
        translation: [Number(tx), 0, 0],
        translation_unit: "m",
      });
      setSpatialRes({
        original: res.original.components,
        transformed: res.transformed.components,
        quaternion: res.quaternion_xyzw,
        matrix: res.rotation_matrix,
      });
      const oRes = await client.analyzeOrientation({
        mode: "axis_angle",
        axis: [0, 0, 1],
        angle_deg: Number(angleDeg),
      });
      setOrientRes(oRes as unknown as Record<string, unknown>);
    } catch (err) {
      setSpatialErr(err instanceof Error ? err.message : String(err));
    }
  };

  const runTensor = async () => {
    const res = await client.analyzeTensor({
      components: [
        [100, 20, 0],
        [20, 50, 0],
        [0, 0, 10],
      ],
      unit: "MPa",
      kind: "normal_stress",
      symmetry: "symmetric",
      rotate_axis: [0, 0, 1],
      rotate_angle_deg: Number(angleDeg),
    });
    setTensorRes({
      rotated: res.rotated.components,
      principal_values: res.principal_values,
      trace: res.trace,
    });
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="esl-panel p-4 space-y-3">
          <h2 className="text-sm font-semibold text-slate-200">3D Frame & Vector Controls</h2>
          <div className="grid grid-cols-3 gap-2">
            <input className="esl-input font-mono" value={vx} onChange={(e) => setVx(e.target.value)} aria-label="X" />
            <input className="esl-input font-mono" value={vy} onChange={(e) => setVy(e.target.value)} aria-label="Y" />
            <input className="esl-input font-mono" value={vz} onChange={(e) => setVz(e.target.value)} aria-label="Z" />
          </div>
          <label className="block text-xs text-slate-400">
            Category
            <select className="esl-input mt-1 w-full" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="free_vector">free_vector (translation-invariant)</option>
              <option value="spatial_point">spatial_point (translates + rotates)</option>
              <option value="displacement">displacement</option>
              <option value="axial">axial</option>
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-slate-400">
              Z-Rotation (deg)
              <input className="esl-input mt-1 w-full font-mono" value={angleDeg} onChange={(e) => setAngleDeg(e.target.value)} />
            </label>
            <label className="text-xs text-slate-400">
              X-Translation (m)
              <input className="esl-input mt-1 w-full font-mono" value={tx} onChange={(e) => setTx(e.target.value)} />
            </label>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="esl-btn" onClick={runTransform}>
              Compute via ESL
            </button>
            <button type="button" className="esl-btn-secondary" onClick={() => setOrthographic((o) => !o)}>
              {orthographic ? "Perspective" : "Orthographic"}
            </button>
          </div>
          {spatialErr && <div className="text-xs text-rose-300">{spatialErr}</div>}
          {spatialRes && (
            <div className="rounded border border-[#2a313c] bg-[#0d1117] p-2.5 font-mono text-xs space-y-1">
              <div className="text-slate-400">Authoritative Result:</div>
              <div className="text-cyan-300">
                [{spatialRes.transformed.map((c) => c.toFixed(6)).join(", ")}]
              </div>
              <div className="text-slate-400">
                Quat (xyzw): [{spatialRes.quaternion.map((c) => c.toFixed(4)).join(", ")}]
              </div>
            </div>
          )}
        </div>

        <div className="esl-panel p-4 space-y-3 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">
              3D Viewport (+Z Up, Right-Handed) — {progress < 1 ? "Interpolated Preview" : "Authoritative ESL State"}
            </h2>
            <div className="flex items-center gap-2">
              <button type="button" className="esl-btn-secondary text-xs" onClick={() => setPlaying((p) => !p)}>
                {playing ? "Pause" : "Play"}
              </button>
              <button
                type="button"
                className="esl-btn-secondary text-xs"
                onClick={() => {
                  setPlaying(false);
                  setProgress(1);
                }}
              >
                Reset
              </button>
            </div>
          </div>
          <SpatialViewport3D
            original={spatialRes?.original ?? [Number(vx) || 1, Number(vy) || 0, Number(vz) || 0]}
            transformed={spatialRes?.transformed ?? [Number(vx) || 1, Number(vy) || 0, Number(vz) || 0]}
            quaternion={spatialRes?.quaternion ?? [0, 0, 0, 1]}
            translation={[Number(tx) || 0, 0, 0]}
            progress={progress}
            isPoint={category === "spatial_point"}
            orthographic={orthographic}
          />
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={progress}
            onChange={(e) => {
              setPlaying(false);
              setProgress(Number(e.target.value));
            }}
            className="w-full accent-cyan-500"
            aria-label="Animation timeline scrub"
          />
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="esl-panel p-4 space-y-2">
          <h3 className="text-sm font-semibold text-slate-200">Orientation & Quaternion Diagnostics</h3>
          <pre className="max-h-48 overflow-auto rounded border border-[#2a313c] bg-[#0d1117] p-2.5 text-xs text-slate-300">
            {orientRes ? JSON.stringify(orientRes, null, 2) : "Run 'Compute via ESL' to inspect SO(3), q/-q equivalence, and gimbal-lock status."}
          </pre>
        </div>
        <div className="esl-panel min-w-0 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-200">Second-Order Stress Tensor Lab</h3>
            <button type="button" className="esl-btn-secondary text-xs" onClick={runTensor}>
              Rotate Stress Tensor
            </button>
          </div>
          {tensorRes && (
            <div className="grid gap-3 md:grid-cols-2">
              <MatrixHeatmap matrix={tensorRes.rotated} labels={["X", "Y", "Z"]} title={`Rotated T' (MPa), tr=${tensorRes.trace.toFixed(2)}`} />
              {tensorRes.principal_values && <MohrsCircleSvg principals={tensorRes.principal_values} unit="MPa" />}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
