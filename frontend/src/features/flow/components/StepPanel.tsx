import { TokenCard } from "@/features/flow/components/TokenCard";
import type { Flow, Step, TokenKind } from "@/types";

const FRONT_KINDS: TokenKind[] = ["user", "app", "forged", "foreign"];

interface Props {
  flow: Flow;
  step: Step;
  index: number;
}

/** The current step in plain words, with the tokens it carries. */
export function StepPanel({ flow, step, index }: Props) {
  const front = flow.tokens.user ?? flow.tokens.app;
  const sentKind = FRONT_KINDS.find((kind) => flow.tokens[kind]);
  const checking = step.tokens.length === 0 && step.path.length === 1 && step.path[0] === "apim" ? sentKind : undefined;
  return (
    <section className="step-panel">
      <div className="step-meta">
        <span className={`step-id ${step.outcome}`}>{step.id}</span>
        <span className="faint">step {index + 1} of {flow.steps.length}</span>
        <span className={`tag ${step.observed ? "observed" : "inferred"}`} title={step.observed ? "Seen in the real response" : "Inside the platform: worked out from the final response"}>
          {step.observed ? "observed" : "inferred"}
        </span>
      </div>
      <h3>{step.title}</h3>
      <p className={step.outcome === "fail" ? "detail fail" : "detail"}>{step.detail}</p>
      {step.tokens.map((kind) => (
        <TokenCard key={kind} kind={kind} view={flow.tokens[kind]} swappedFrom={kind === "server" ? front : undefined} />
      ))}
      {checking && (
        <>
          <div className="label">Token being checked</div>
          <TokenCard kind={checking} view={flow.tokens[checking]} />
        </>
      )}
    </section>
  );
}
