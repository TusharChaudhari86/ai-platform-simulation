import { Lock } from "@/features/flow/components/BlackBox";
import type { Point } from "@/features/flow/lib/layout";

interface Props {
  at: Point;
  label: string;
  color: string;
  /** Position in a stack when several things travel together. */
  slot: number;
  failed: boolean;
  /** The token's value as sent (signature hidden), or a note that the frontend never sees it. */
  value?: string;
  valueHidden?: boolean;
  /** An internal token: drawn with a padlock. */
  locked?: boolean;
  /** Horizontal squeeze while the chip flips into another token (1 = flat on). */
  scale?: number;
}

const HEIGHT = 22;
const WITH_VALUE = 36;
const LOCK_ROOM = 16;

/** One thing travelling along an edge: a token, a request, a response or a refusal. */
export function TokenChip({ at, label, color, slot, failed, value, valueHidden, locked = false, scale = 1 }: Props) {
  const height = value ? WITH_VALUE : HEIGHT;
  const width = 30 + Math.max(label.length * 6.4, (value?.length ?? 0) * 6.1) + (locked ? LOCK_ROOM : 0);
  const centreY = at.y + slot * (height + 4);
  return (
    <g
      className={`chip-travel${failed ? " failed" : ""}${locked ? " locked" : ""}`}
      transform={`translate(${at.x}, ${centreY}) scale(${Math.max(scale, 0.02)}, 1) translate(${-width / 2}, ${-height / 2})`}
    >
      <rect width={width} height={height} rx={11} style={{ stroke: color }} />
      <circle cx={12} cy={11} r={4.5} fill={color} />
      <text x={22} y={15}>{label}</text>
      {locked && <Lock x={width - LOCK_ROOM - 2} y={5} />}
      {value && <text className={`chip-value${valueHidden ? " hidden-value" : ""}`} x={22} y={29}>{value}</text>}
    </g>
  );
}
