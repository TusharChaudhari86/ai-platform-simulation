import { edgeKey } from "@/flow/layout";
import type { PlayerState } from "@/flow/player";
import type { NodeId, Outcome, Step, TokenKind } from "@/types";

export type CheckState = Outcome | "active" | "pending";

const isDone = (i: number, player: PlayerState): boolean => i < player.index || (i === player.index && player.progress >= 1);

/** State of each check inside a node (steps whose path is that one node), by step id. */
export function checkStates(steps: Step[], player: PlayerState, node: NodeId): Record<string, CheckState> {
  const states: Record<string, CheckState> = {};
  steps.forEach((step, i) => {
    if (step.path.length !== 1 || step.path[0] !== node) return;
    states[step.id] = isDone(i, player) ? step.outcome : i === player.index ? "active" : "pending";
  });
  return states;
}

/** Edges already travelled, and the ones in use right now. */
export function edgeStates(steps: Step[], player: PlayerState): { visited: Set<string>; active: Set<string>; failed: boolean } {
  const visited = new Set<string>();
  const active = new Set<string>();
  steps.slice(0, player.index + 1).forEach((step, i) => {
    for (let hop = 0; hop < step.path.length - 1; hop++) {
      (i === player.index ? active : visited).add(edgeKey(step.path[hop] as NodeId, step.path[hop + 1] as NodeId));
    }
  });
  return { visited, active, failed: steps[player.index]?.outcome === "fail" };
}

/**
 * Tokens each node holds after the steps played so far: a token stays where it was delivered.
 * mcp-gateway removes the server token once it has checked it (E10). Entra issues tokens and holds none.
 */
export function heldTokens(steps: Step[], player: PlayerState): Partial<Record<NodeId, TokenKind[]>> {
  const held: Partial<Record<NodeId, TokenKind[]>> = {};
  steps.forEach((step, i) => {
    if (!isDone(i, player) || step.outcome === "fail") return;
    const node = step.path[step.path.length - 1] as NodeId;
    if (node === "entra") return;
    if (step.path.length === 1) {
      if (step.id === "E10") held[node] = (held[node] ?? []).filter((kind) => kind !== "server");
      return;
    }
    held[node] = [...new Set([...(held[node] ?? []), ...step.tokens])];
  });
  return held;
}
