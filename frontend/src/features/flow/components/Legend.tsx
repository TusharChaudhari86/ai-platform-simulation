import { TOKENS } from "@/features/flow/lib/tokens";
import type { Step, TokenKind } from "@/types";

/** The kinds of token in this run, in the order they first appear. */
export function Legend({ steps }: { steps: Step[] }) {
  const kinds = [...new Set(steps.flatMap((step) => step.tokens))] as TokenKind[];
  if (kinds.length === 0) return null;
  return (
    <div className="legend">
      {kinds.map((kind) => (
        <span key={kind} title={TOKENS[kind].what}>
          <i className="dot" style={{ background: TOKENS[kind].color }} />
          {TOKENS[kind].label}
        </span>
      ))}
      <span>
        <i className="swatch-black-box" />
        black box: the user / app never sees it
      </span>
      <span className="faint">🔒 internal token · a dot on a box: it holds that token</span>
    </div>
  );
}
