import { BlackBoxArea, BlackBoxDefs, BlackBoxSeal, PublicDoor } from "@/features/flow/components/BlackBox";
import { checkStates, edgeStates, heldTokens } from "@/features/flow/lib/derive";
import { CHECKLISTS, DiagramNode } from "@/features/flow/components/DiagramNode";
import { callerSees, edgeKey, edgeLine, EDGES, NODES, pointOnPath, VIEW, ZONES } from "@/features/flow/lib/layout";
import { type PlayerState, travel } from "@/features/flow/lib/player";
import { cargoFor, edgeTokens, isSwapForward, swapActive, swapAt, swapMotion } from "@/features/flow/lib/swap";
import { SwapBadge } from "@/features/flow/components/SwapBadge";
import { TokenChip } from "@/features/flow/components/TokenChip";
import { TOKENS } from "@/features/flow/lib/tokens";
import type { Step, TokenKind, TokenView } from "@/types";

/** platform: everything, as the platform team sees it. caller: what a user or app can see from outside. */
export type DiagramView = "platform" | "caller";

interface Props {
  steps: Step[];
  player: PlayerState;
  reducedMotion: boolean;
  tokens: Partial<Record<TokenKind, TokenView>>;
  view: DiagramView;
}

/** The network, with whatever the current step carries moving along its edges. */
export function NetworkDiagram({ steps, player, reducedMotion, tokens, view }: Props) {
  const current = steps[player.index];
  const edges = edgeStates(steps, player);
  const colours = edgeTokens(steps, player);
  const held = heldTokens(steps, player);
  // The swap step stops halfway to flip; every other step travels in one eased move.
  const motion = reducedMotion ? { t: 1, phase: 1 } : isSwapForward(current) ? swapMotion(player.progress) : { t: travel(player.progress), phase: 1 };
  const at = current && current.path.length > 1 ? pointOnPath(current.path, motion.t) : null;
  const failed = current?.outcome === "fail";
  const cargo = cargoFor(steps, player.index, tokens, motion.phase);
  const swapping = swapActive(steps, player.index);
  const swap = steps.map((_, i) => swapAt(steps, i)).find(Boolean) ?? null;
  const sealed = view === "caller";
  // Caller's view: steps wholly inside the platform (APIM to Entra, the gateway's calls) do not happen for the caller.
  const shown = !sealed || (current ? callerSees(current.path) : true);

  return (
    <svg className={`diagram view-${view}`} viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} role="img" aria-label="Network from the user to the MCP server and the model">
      <BlackBoxDefs />
      {ZONES.map((zone) => (
        <g key={zone.label} className="zone">
          <rect x={zone.x} y={zone.y} width={zone.w} height={zone.h} rx={14} />
          <text x={zone.x + 12} y={zone.y + 18}>{zone.label}</text>
        </g>
      ))}
      <BlackBoxArea />
      {EDGES.filter(([a, b]) => !sealed || callerSees([a, b])).map(([a, b]) => {
        const key = edgeKey(a, b);
        const [from, to] = edgeLine(a, b);
        const state = edges.active.has(key) ? (edges.failed ? "failed" : "active") : edges.visited.has(key) ? "visited" : "";
        const kind = colours.get(key);
        const stroke = state && state !== "failed" && kind ? TOKENS[kind].color : undefined;
        return <line key={key} className={`edge ${state}`} style={stroke ? { stroke } : undefined} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />;
      })}
      {Object.values(NODES).map((node) => {
        const inStep = shown && (current?.path.includes(node.id) ?? false);
        const refuses = failed && inStep && (current?.path.length === 1 || current?.path[0] === node.id) && current?.path[current.path.length - 1] !== "frontend";
        return (
          <DiagramNode
            key={node.id}
            node={node}
            state={refuses ? "fail" : inStep ? "active" : "idle"}
            held={held[node.id] ?? []}
            checks={CHECKLISTS[node.id] ? checkStates(steps, player, (CHECKLISTS[node.id] ?? []).map(([id]) => id)) : undefined}
          />
        );
      })}
      <SwapBadge state={swapping ? (failed ? "fail" : "active") : "idle"} swap={swap} />
      {at &&
        shown &&
        cargo.map((item, i) => (
          <TokenChip
            key={item.label}
            at={at}
            label={item.label}
            color={item.color}
            slot={i - (cargo.length - 1) / 2}
            failed={failed}
            value={item.value}
            valueHidden={item.valueHidden}
            locked={item.locked}
            scale={item.scale}
          />
        ))}
      {sealed && <BlackBoxSeal />}
      <PublicDoor />
    </svg>
  );
}
