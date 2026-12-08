import { SWAP_POINT } from "@/features/flow/lib/layout";
import type { Swap } from "@/features/flow/lib/swap";
import { TOKENS } from "@/features/flow/lib/tokens";

interface Props {
  state: "idle" | "active" | "fail";
  /** The tokens of this run's swap, for the two dots; defaults to user to server. */
  swap?: Swap | null;
}

/** Where the front token is replaced by the server token (on-behalf-of exchange at Entra). */
export function SwapBadge({ state, swap }: Props) {
  const from = TOKENS[swap?.from ?? "user"].color;
  const to = TOKENS[swap?.to ?? "server"].color;
  const { x, y } = SWAP_POINT;
  return (
    <g className={`swap-badge ${state}`} transform={`translate(${x}, ${y})`}>
      <title>Token swap: APIM trades the caller's token at Entra (on-behalf-of) for a server token for mcp-gateway. The caller's token ends at APIM.</title>
      <circle className="swap-ring" r={13} />
      <g className="swap-arrows">
        <path d="M-6 -2.5a6.5 6.5 0 0 1 11-3.2M6 2.5a6.5 6.5 0 0 1-11 3.2" />
        <path d="M5 -9.2l0.3 3.8-3.8 0.4M-5 9.2l-0.3-3.8 3.8-0.4" />
      </g>
      <circle cx={-6} cy={22} r={3.4} fill={from} />
      <path className="swap-to" d="M-1.5 22h3" />
      <circle cx={6} cy={22} r={3.4} fill={to} />
      <text x={0} y={-22}>token swap</text>
    </g>
  );
}
