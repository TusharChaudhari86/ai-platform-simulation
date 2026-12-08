import { CLAIMS, claimText, TOKENS } from "@/features/flow/lib/tokens";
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
        {meta.internal ? (
          <span className="tag internal" title="Exists only inside the platform; shown here because token trace is on in DEV">inside the black box</span>
        ) : (
          <span className="tag visible" title="The caller holds or sees this one">visible to the user / app</span>
        )}
      </div>
      <div className="token-what">{meta.what}</div>
      {view?.encoded ? (
        <div className="encoded" title="The token as sent: header.payload.signature (base64url). The signature stays on the server.">
          <span className="enc-header">{view.encoded.header}</span>.<span className="enc-payload">{view.encoded.payload}</span>.
          <span className="enc-signature">[signature hidden, {view.encoded.signature_chars} characters]</span>
        </div>
      ) : view ? null : meta.hiddenIn ? (
        <div className="encoded-note">Value: not reported by the platform (token trace off); it exists only in {meta.hiddenIn}.</div>
      ) : null}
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
