import { checkStates, edgeStates, heldTokens } from "@/flow/derive";
import { DiagramNode } from "@/flow/DiagramNode";
import { edgeKey, edgeLine, EDGES, NODES, payloadLabel, pointOnPath, VIEW, ZONES } from "@/flow/layout";
import { type PlayerState, travel } from "@/flow/player";
import { TokenChip } from "@/flow/TokenChip";
import { TOKENS } from "@/flow/tokens";
import type { Step } from "@/types";

interface Props {
  steps: Step[];
  player: PlayerState;
  reducedMotion: boolean;
}

/** The network, with whatever the current step carries moving along its edges. */
export function NetworkDiagram({ steps, player, reducedMotion }: Props) {
  const current = steps[player.index];
  const edges = edgeStates(steps, player);
  const held = heldTokens(steps, player);
  const moving = current && current.path.length > 1 ? current : null;
  const at = moving ? pointOnPath(moving.path, reducedMotion ? 1 : travel(player.progress)) : null;
  const failed = current?.outcome === "fail";
  const cargo = moving
    ? moving.tokens.length > 0
      ? moving.tokens.map((kind) => ({ label: TOKENS[kind].label, color: TOKENS[kind].color }))
      : [{ label: payloadLabel(moving), color: failed ? "var(--danger)" : "var(--muted)" }]
    : [];

  return (
    <svg className="diagram" viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} role="img" aria-label="Network from the user to the MCP server and the model">
      {ZONES.map((zone) => (
        <g key={zone.label} className="zone">
          <rect x={zone.x} y={zone.y} width={zone.w} height={zone.h} rx={14} />
          <text x={zone.x + 12} y={zone.y + 18}>{zone.label}</text>
        </g>
      ))}
      {EDGES.map(([a, b]) => {
        const key = edgeKey(a, b);
        const [from, to] = edgeLine(a, b);
        const state = edges.active.has(key) ? (edges.failed ? "failed" : "active") : edges.visited.has(key) ? "visited" : "";
        return <line key={key} className={`edge ${state}`} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />;
      })}
      {Object.values(NODES).map((node) => {
        const inStep = current?.path.includes(node.id) ?? false;
        const refuses = failed && current?.path.length === 1 && inStep;
        return (
          <DiagramNode
            key={node.id}
            node={node}
            state={refuses ? "fail" : inStep ? "active" : "idle"}
            held={held[node.id] ?? []}
            checks={node.id === "apim" ? checkStates(steps, player, "apim") : undefined}
          />
        );
      })}
      {at && cargo.map((item, i) => <TokenChip key={item.label} at={at} label={item.label} color={item.color} slot={i - (cargo.length - 1) / 2} failed={failed} />)}
    </svg>
  );
}
