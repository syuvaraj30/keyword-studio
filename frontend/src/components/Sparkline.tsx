import type { MonthlySearchPoint } from "../types";

interface SparklineProps {
  points: MonthlySearchPoint[];
  height?: number;
  width?: number;
}

export function Sparkline({ points, height = 24, width = 76 }: SparklineProps) {
  if (!points || points.length < 2) {
    return <span className="text-xs text-slate-400">—</span>;
  }

  const ordered = [...points]
    .sort((a, b) => (a.year !== b.year ? a.year - b.year : a.month - b.month))
    .slice(-12);

  const values = ordered.map((p) => p.search_volume);
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const range = Math.max(max - min, 1);

  const coords = ordered.map((pt, idx) => {
    const x = (idx / (ordered.length - 1)) * (width - 4) + 2;
    const y = height - 3 - ((pt.search_volume - min) / range) * (height - 6);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className="inline-block overflow-visible"
      aria-label="12-month search trend"
    >
      <polyline
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="text-indigo-500"
        points={coords.join(" ")}
      />
    </svg>
  );
}
