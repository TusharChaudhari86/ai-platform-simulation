import { CLAIMS, claimText, TOKENS } from "@/flow/tokens";
import type { TokenKind, TokenView } from "@/types";

/** Claims worth comparing across the swap at APIM. */
const COMPARED = new Set(["aud", "azp", "oid"]);

interface Props {
  kind: TokenKind;
  view?: TokenView;
  /** The front token this one was swapped for, to show what changed. */
  swappedFrom?: TokenView;
}

export function TokenCard({ kind, view, swappedFrom }: Props) {
  const meta = TOKENS[kind];
  return (
    <div className="token-card" style={{ borderLeftColor: meta.color }}>
      <div className="token-head">
        <span className="dot" style={{ background: meta.color }} />
        <b>{view?.label ?? meta.label}</b>
      </div>
      <div className="token-what">{meta.what}</div>
      {view && (
        <dl className="claims">
          {CLAIMS.filter(([claim]) => claim in view.claims).map(([claim, meaning]) => {
            const before = swappedFrom?.claims[claim];
            const compare = swappedFrom && COMPARED.has(claim) && before !== undefined;
            const same = JSON.stringify(before) === JSON.stringify(view.claims[claim]);
            return (
              <div key={claim} className="claim">
                <dt>
                  <code>{claim}</code>
                  <span>{meaning}</span>
                </dt>
                <dd>
                  {claimText(claim, view.claims[claim])}
                  {compare && <span className={`tag ${same ? "same" : "changed"}`}>{same ? "same" : "changed"}</span>}
                </dd>
              </div>
            );
          })}
        </dl>
      )}
    </div>
  );
}
