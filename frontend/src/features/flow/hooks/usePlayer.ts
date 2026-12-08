import { useCallback, useEffect, useState } from "react";
import { type PlayerState, seek, START, tick } from "@/features/flow/lib/player";
import type { Step } from "@/types";

/** A frame after the tab was in the background must not skip steps. */
const MAX_FRAME_MS = 100;

export interface Player {
  state: PlayerState;
  toggle: () => void;
  restart: () => void;
  goTo: (index: number) => void;
}

/** Plays a list of steps with requestAnimationFrame; restarts whenever the steps change. */
export function usePlayer(steps: Step[], speed: number): Player {
  const [state, setState] = useState<PlayerState>(START);

  useEffect(() => {
    setState({ ...START, playing: steps.length > 0 });
  }, [steps]);

  useEffect(() => {
    if (!state.playing) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function loop(now) {
      const elapsed = Math.max(0, Math.min(now - last, MAX_FRAME_MS));
      last = now;
      setState((current) => tick(current, elapsed, steps, speed));
      frame = requestAnimationFrame(loop);
    });
    return () => cancelAnimationFrame(frame);
  }, [state.playing, steps, speed]);

  const restart = useCallback(() => setState({ ...START, playing: steps.length > 0 }), [steps]);
  const goTo = useCallback((index: number) => setState(seek(index, steps)), [steps]);
  const toggle = useCallback(
    () =>
      setState((current) => {
        const finished = current.index >= steps.length - 1 && current.progress >= 1;
        if (finished) return { ...START, playing: steps.length > 0 };
        return { ...current, playing: !current.playing };
      }),
    [steps],
  );
  return { state, toggle, restart, goTo };
}
