import { edgeKey } from "@/features/flow/lib/layout";
import type { PlayerState } from "@/features/flow/lib/player";
import type { NodeId, Outcome, Step, TokenKind } from "@/types";

export type CheckState = Outcome | "active" | "pending";

const isDone = (i: number, player: PlayerState): boolean => i < player.index || (i === player.index && player.progress >= 1);

/**
 * State of each listed check, by step id: pending, active while one of its steps
 * plays, then failed if any of its steps failed, else the outcome of its last step.
 * A check may span several steps (the gateway's credential step goes to Key Vault and back).
 */
export function checkStates(steps: Step[], player: PlayerState, ids: string[]): Record<string, CheckState> {
  const states: Record<string, CheckState> = {};
  for (const id of ids) {
    const mine = steps.map((step, i) => ({ step, i })).filter(({ step }) => step.id === id);
    if (mine.length === 0) continue;
    if (mine.some(({ i }) => i === player.index && !isDone(i, player))) states[id] = "active";
    else if (mine.some(({ step, i }) => isDone(i, player) && step.outcome === "fail")) states[id] = "fail";
    else if (mine.every(({ i }) => isDone(i, player))) states[id] = (mine[mine.length - 1] as { step: Step }).step.outcome;
    else states[id] = mine.some(({ i }) => i <= player.index) ? "active" : "pending";
  }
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

/** Nodes that issue or hand out tokens without keeping what is sent to them. */
const NO_HOLD: NodeId[] = ["entra"];

/** Tokens each node holds after the steps played so far: a token stays where it was delivered. */
export function heldTokens(steps: Step[], player: PlayerState): Partial<Record<NodeId, TokenKind[]>> {
  const held: Partial<Record<NodeId, TokenKind[]>> = {};
  steps.forEach((step, i) => {
    if (!isDone(i, player) || step.outcome === "fail" || step.path.length < 2) return;
    const node = step.path[step.path.length - 1] as NodeId;
    if (NO_HOLD.includes(node)) return;
    held[node] = [...new Set([...(held[node] ?? []), ...step.tokens])];
  });
  return held;
}
