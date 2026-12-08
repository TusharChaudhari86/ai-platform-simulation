import type { Step } from "@/types";

interface Props {
  steps: Step[];
  current: number;
  onPick: (index: number) => void;
}

/** Every step of the run; click one to jump to it. */
export function StepList({ steps, current, onPick }: Props) {
  return (
    <section>
      <div className="label">All steps</div>
      <ol className="step-list">
        {steps.map((step, i) => (
          <li key={i}>
            <button className={`step-row${i === current ? " current" : ""}${i < current ? " done" : ""}`} onClick={() => onPick(i)}>
              <span className={`step-id ${i <= current ? step.outcome : ""}`}>{step.id}</span>
              <span className="step-title">{step.title}</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
