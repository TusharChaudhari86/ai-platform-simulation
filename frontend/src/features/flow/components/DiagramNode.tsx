import type { CheckState } from "@/features/flow/lib/derive";
import type { NodeBox } from "@/features/flow/lib/layout";
import { TOKENS } from "@/features/flow/lib/tokens";
import type { NodeId, TokenKind } from "@/types";

/** The checks drawn inside a node, in the order they run, by step id. */
export const CHECKLISTS: Partial<Record<NodeId, [string, string][]>> = {
  apim: [
    ["E3", "Kill switch"],
    ["E4", "Valid token"],
    ["E5", "Permission"],
    ["E6", "Block list"],
    ["E5g", "Access group"],
    ["E7", "Rate / token limit"],
  ],
  gateway: [
    ["G1", "1. Capture"],
    ["G1k", "1. Kill switch"],
    ["G2", "2. Server access"],
    ["G3", "3. Policy"],
    ["G4", "4. Credentials"],
    ["G3r", "Response check"],
  ],
};
const MARK: Record<CheckState, string> = { ok: "✓", fail: "✕", skip: "–", active: "●", pending: "·" };
const ROW = 27;

interface Props {
  node: NodeBox;
  state: "idle" | "active" | "fail";
  held: TokenKind[];
  checks?: Record<string, CheckState>;
}

export function DiagramNode({ node, state, held, checks }: Props) {
  const left = node.x - node.w / 2;
  const top = node.y - node.h / 2;
  return (
    <g className={`node ${state}`}>
      <rect x={left} y={top} width={node.w} height={node.h} rx={10} />
      <image href={`/icons/${node.icon}.svg`} x={left + 12} y={top + 14} width={28} height={28} />
      <text className="node-label" x={left + 50} y={top + 27}>{node.label}</text>
      <text className="node-sub" x={left + 50} y={top + 44}>{node.sub}</text>
      {checks &&
        (CHECKLISTS[node.id] ?? []).map(([id, label], i) => {
          const check = checks[id] ?? "pending";
          return (
            <g key={id} className={`check ${check}`} transform={`translate(${left + 14}, ${top + 66 + i * ROW})`}>
              <rect width={node.w - 28} height={ROW - 5} rx={5} />
              <text className="check-mark" x={11} y={15}>{MARK[check]}</text>
              <text className="check-label" x={26} y={15}>{label}</text>
            </g>
          );
        })}
      {held.map((kind, i) => (
        <circle key={kind} className="held" cx={left + node.w - 16 - i * 14} cy={top} r={5.5} fill={TOKENS[kind].color}>
          <title>{`holds the ${TOKENS[kind].label}`}</title>
        </circle>
      ))}
    </g>
  );
}
