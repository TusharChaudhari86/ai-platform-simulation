import { isSwapForward } from "@/features/flow/lib/swap";
import type { Step } from "@/types";

export interface PlayerState {
  index: number;
  /** 0..1 through the current step. */
  progress: number;
  playing: boolean;
}

export const START: PlayerState = { index: 0, progress: 0, playing: false };
/** Share of a step spent moving; the rest holds still so the step can be read. */
const MOVING = 0.65;

/** The swap step stops halfway so the token can be seen turning into the server token. */
const SWAP_MS = 4200;

/** How long a step takes at speed 1, in milliseconds. */
export function duration(step: Step): number {
  if (isSwapForward(step)) return SWAP_MS;
  const hops = step.path.length - 1;
  return hops < 1 ? 1100 : 900 * hops + 900;
}

/** Eased 0..1 position of whatever travels in this step. */
export function travel(progress: number): number {
  const t = Math.min(progress / MOVING, 1);
  return t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
}

/** The state after `elapsedMs` of playback. Stops, finished, on the last step. */
export function tick(state: PlayerState, elapsedMs: number, steps: Step[], speed: number): PlayerState {
  const step = steps[state.index];
  if (!state.playing || !step) return state;
  const progress = state.progress + (elapsedMs * speed) / duration(step);
  if (progress < 1) return { ...state, progress };
  if (state.index >= steps.length - 1) return { index: state.index, progress: 1, playing: false };
  return { index: state.index + 1, progress: 0, playing: true };
}

/** Jump to a step and show it finished, paused. */
export function seek(index: number, steps: Step[]): PlayerState {
  return { index: Math.min(Math.max(index, 0), Math.max(steps.length - 1, 0)), progress: 1, playing: false };
}
