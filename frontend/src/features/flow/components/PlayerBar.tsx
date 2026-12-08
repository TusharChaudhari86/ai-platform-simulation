import type { Player } from "@/features/flow/hooks/usePlayer";

interface Props {
  player: Player;
  total: number;
  speed: number;
  onSpeed: (speed: number) => void;
}

const SPEEDS = [0.5, 1, 2];

export function PlayerBar({ player, total, speed, onSpeed }: Props) {
  const { state } = player;
  return (
    <div className="player">
      <button className="ghost" onClick={player.restart} title="Play again from the start" aria-label="Restart">⏮</button>
      <button className="ghost" onClick={() => player.goTo(state.index - 1)} disabled={state.index === 0} aria-label="Previous step">◀</button>
      <button className="primary play" onClick={player.toggle} aria-label={state.playing ? "Pause" : "Play"}>{state.playing ? "Pause" : "Play"}</button>
      <button className="ghost" onClick={() => player.goTo(state.index + 1)} disabled={state.index >= total - 1} aria-label="Next step">▶</button>
      <div className="track" aria-hidden="true">
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={i < state.index ? "done" : i === state.index ? "now" : ""} />
        ))}
      </div>
      <div className="speeds" role="group" aria-label="Speed">
        {SPEEDS.map((value) => (
          <button key={value} className={`small ${value === speed ? "on" : "ghost"}`} onClick={() => onSpeed(value)}>{value}×</button>
        ))}
      </div>
    </div>
  );
}
