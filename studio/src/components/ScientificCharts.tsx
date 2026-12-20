export function DimensionBars({ dimension }: { dimension: Record<string, string> }) {
  const order = ["M", "L", "T", "I", "Theta", "N", "J"];
  return (
    <div className="grid grid-cols-7 gap-2" aria-label="SI base dimension exponents">
      {order.map((sym) => {
        const exp = dimension[sym] ?? "0";
        const active = exp !== "0";
        return (
          <div
            key={sym}
            className={`rounded border px-2 py-2 text-center font-mono text-xs ${
              active
                ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-200"
                : "border-[#2a313c] bg-[#0d1117] text-slate-500"
            }`}
          >
            <div className="font-semibold">{sym === "Theta" ? "Θ" : sym}</div>
            <div className="mt-1 text-sm">{exp}</div>
          </div>
        );
      })}
    </div>
  );
}

export function MatrixHeatmap({
  matrix,
  labels,
  title,
}: {
  matrix: number[][];
  labels: string[];
  title: string;
}) {
  const flat = matrix.flat();
  const maxAbs = Math.max(1e-12, ...flat.map((v) => Math.abs(v)));
  return (
    <div className="space-y-2">
      <div className="text-xs font-medium text-slate-400">{title}</div>
      <div className="overflow-x-auto">
        <table className="border-collapse font-mono text-xs">
          <thead>
            <tr>
              <th className="p-1.5" />
              {labels.map((l) => (
                <th key={l} className="p-1.5 text-slate-400">
                  {l}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matrix.map((row, rIdx) => (
              <tr key={labels[rIdx] ?? rIdx}>
                <td className="p-1.5 font-semibold text-slate-400">{labels[rIdx] ?? rIdx}</td>
                {row.map((val, cIdx) => {
                  const intensity = Math.min(1, Math.abs(val) / maxAbs);
                  const bg =
                    val >= 0
                      ? `rgba(6, 182, 212, ${0.12 + 0.55 * intensity})`
                      : `rgba(244, 63, 94, ${0.12 + 0.55 * intensity})`;
                  return (
                    <td
                      key={cIdx}
                      style={{ backgroundColor: bg }}
                      className="border border-[#2a313c] px-2.5 py-1.5 text-right text-slate-100"
                    >
                      {val.toPrecision(4)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function TornadoChart({
  entries,
  unit,
}: {
  entries: Array<{ name: string; value: number }>;
  unit: string;
}) {
  const maxVal = Math.max(1e-12, ...entries.map((e) => Math.abs(e.value)));
  return (
    <div className="space-y-2" aria-label="Sensitivity Tornado Chart">
      <div className="text-xs font-medium text-slate-400">Variance / Sensitivity Breakdown ({unit})</div>
      {entries.map((e) => {
        const pct = Math.min(100, (Math.abs(e.value) / maxVal) * 100);
        return (
          <div key={e.name} className="space-y-1">
            <div className="flex justify-between font-mono text-xs">
              <span className="text-slate-200">{e.name}</span>
              <span className="text-cyan-300">{e.value.toPrecision(4)}</span>
            </div>
            <div className="h-2.5 w-full rounded bg-[#0d1117]">
              <div
                className="h-2.5 rounded bg-cyan-500"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function MohrsCircleSvg({ principals, unit }: { principals: [number, number, number]; unit: string }) {
  const s1 = principals[0];
  const s3 = principals[2];
  const center = (s1 + s3) / 2;
  const radius = Math.max(1e-9, Math.abs(s1 - s3) / 2);
  const pad = radius * 1.4;
  const minX = center - pad;
  const maxX = center + pad;
  const mapX = (x: number) => 20 + ((x - minX) / (maxX - minX)) * 240;
  const cx = mapX(center);
  const rPx = (radius / (maxX - minX)) * 240;
  return (
    <div className="space-y-1">
      <div className="text-xs font-medium text-slate-400">
        Mohr&apos;s Circle (σ₁ = {s1.toFixed(2)}, σ₃ = {s3.toFixed(2)} {unit})
      </div>
      <svg viewBox="0 0 280 160" className="w-full max-w-xs rounded border border-[#2a313c] bg-[#0d1117]">
        <line x1="15" y1="80" x2="265" y2="80" stroke="#334155" strokeWidth="1" />
        <circle cx={cx} cy="80" r={rPx} fill="rgba(6,182,212,0.12)" stroke="#06b6d4" strokeWidth="2" />
        <circle cx={mapX(s1)} cy="80" r="3.5" fill="#22d3ee" />
        <circle cx={mapX(s3)} cy="80" r="3.5" fill="#22d3ee" />
        <text x={mapX(s1) - 10} y="72" fill="#cbd5e1" fontSize="9">
          σ₁
        </text>
        <text x={mapX(s3) - 6} y="72" fill="#cbd5e1" fontSize="9">
          σ₃
        </text>
      </svg>
    </div>
  );
}
