import { edgeKey, payloadLabel } from "@/features/flow/lib/layout";
import type { PlayerState } from "@/features/flow/lib/player";
import { chipValue, TOKENS } from "@/features/flow/lib/tokens";
import type { NodeId, Step, TokenKind, TokenView } from "@/types";

/** The identity swap at APIM: the front token the caller sent, replaced by the server token. */
export interface Swap {
  from: TokenKind;
  to: TokenKind;
}

const FRONT: TokenKind[] = ["user", "app"];
/** Swap step timeline (share of the step): reach the swap point, flip there, leave, then rest. */
const ARRIVE = 0.3;
const FLIPPED = 0.6;
const LEAVE = 0.85;

/** APIM forwarding the server token to mcp-gateway: the step that shows the swap. */
export function isSwapForward(step: Step | undefined): boolean {
  return Boolean(step && step.outcome !== "fail" && step.path.length === 2 && step.path[0] === "apim" && step.path[1] === "gateway" && step.tokens.includes("server"));
}

/** On APIM's forward to mcp-gateway: which front token the server token replaced. Null on other steps. */
export function swapAt(steps: Step[], index: number): Swap | null {
  if (!isSwapForward(steps[index])) return null;
  const sent = steps.slice(0, index).find((s) => s.path[0] === "frontend" && s.path[s.path.length - 1] === "apim");
  const from = sent?.tokens.find((kind) => FRONT.includes(kind));
  return from ? { from, to: "server" } : null;
}

/** The swap as a card flip: squeezes to an edge, then unfolds as the new token. phase: 0..1. */
export function flip(phase: number): { showTo: boolean; scale: number } {
  const p = Math.min(Math.max(phase, 0), 1);
  return { showTo: p >= 0.5, scale: Math.abs(Math.cos(Math.PI * p)) };
}

const ease = (x: number): number => (x < 0.5 ? 2 * x * x : 1 - (-2 * x + 2) ** 2 / 2);

/**
 * Where the chip is (t along the hop) and how far it has flipped, at this point of the swap step:
 * it travels to the swap point halfway, stops there while it turns into the server token, then goes on.
 */
export function swapMotion(progress: number): { t: number; phase: number } {
  const p = Math.min(Math.max(progress, 0), 1);
  if (p < ARRIVE) return { t: 0.5 * ease(p / ARRIVE), phase: 0 };
  if (p < FLIPPED) return { t: 0.5, phase: (p - ARRIVE) / (FLIPPED - ARRIVE) };
  return { t: 0.5 + 0.5 * ease(Math.min((p - FLIPPED) / (LEAVE - FLIPPED), 1)), phase: 1 };
}

/** The swap point is lit while APIM trades the token at Entra (E8) and while the new token leaves. */
export function swapActive(steps: Step[], index: number): boolean {
  const step = steps[index];
  return step?.id === "E8" || swapAt(steps, index) !== null;
}

/** The last token carried along each edge so far, to colour the edge like the token. */
export function edgeTokens(steps: Step[], player: PlayerState): Map<string, TokenKind> {
  const colours = new Map<string, TokenKind>();
  steps.slice(0, player.index + 1).forEach((step) => {
    const kind = step.tokens[0];
    if (!kind || step.outcome === "fail") return;
    for (let hop = 0; hop < step.path.length - 1; hop++) colours.set(edgeKey(step.path[hop] as NodeId, step.path[hop + 1] as NodeId), kind);
  });
  return colours;
}

export interface CargoItem {
  label: string;
  color: string;
  value?: string;
  valueHidden?: boolean;
  /** An internal token: the caller never sees it. */
  locked: boolean;
  /** Horizontal squeeze during the swap flip (1 = flat on). */
  scale: number;
}

function tokenItem(kind: TokenKind, tokens: Partial<Record<TokenKind, TokenView>>, scale = 1): CargoItem {
  const meta = TOKENS[kind];
  const shown = chipValue(tokens[kind]);
  const missing = meta.hiddenIn ? "not reported (token trace off)" : "value not loaded: restart the UI server";
  return { label: meta.label, color: meta.color, value: shown || missing, valueHidden: !shown, locked: Boolean(meta.internal), scale };
}

/** What travels in this step: tokens, the swap flip (at swapPhase 0..1), or a plain request or response. */
export function cargoFor(steps: Step[], index: number, tokens: Partial<Record<TokenKind, TokenView>>, swapPhase: number): CargoItem[] {
  const moving = steps[index];
  if (!moving || moving.path.length < 2) return [];
  const swap = swapAt(steps, index);
  if (swap) {
    const turn = flip(swapPhase);
    return [tokenItem(turn.showTo ? swap.to : swap.from, tokens, turn.scale)];
  }
  if (moving.tokens.length > 0) return moving.tokens.map((kind) => tokenItem(kind, tokens));
  return [{ label: payloadLabel(moving), color: moving.outcome === "fail" ? "var(--danger)" : "var(--muted)", locked: false, scale: 1 }];
}
