import type { Point } from "@/flow/layout";

interface Props {
  at: Point;
  label: string;
  color: string;
  /** Position in a stack when several things travel together. */
  slot: number;
  failed: boolean;
}

const HEIGHT = 22;

/** One thing travelling along an edge: a token, a request, a response or a refusal. */
export function TokenChip({ at, label, color, slot, failed }: Props) {
  const width = 30 + label.length * 6.4;
  return (
    <g className={`chip-travel${failed ? " failed" : ""}`} transform={`translate(${at.x - width / 2}, ${at.y - HEIGHT / 2 + slot * (HEIGHT + 3)})`}>
      <rect width={width} height={HEIGHT} rx={HEIGHT / 2} style={{ stroke: color }} />
      <circle cx={12} cy={HEIGHT / 2} r={4.5} fill={color} />
      <text x={22} y={15}>{label}</text>
    </g>
  );
}
