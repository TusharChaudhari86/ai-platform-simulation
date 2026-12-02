import type { FlowResult } from "@/types";

/** What the frontend got back from APIM for this run. */
export function ResultBar({ result }: { result: FlowResult }) {
  return (
    <div className={`result-bar ${result.ok ? "ok" : "fail"}`}>
      <span className="status">{result.status}</span>
      <span className="result-text">{result.ok ? result.answer : result.message || "Refused"}</span>
      <span className="spacer" />
      <span className="faint mono">{result.ms} ms</span>
      {result.correlation_id && <span className="faint mono" title="x-correlation-id: the same ID at every hop">id {result.correlation_id.slice(0, 8)}</span>}
    </div>
  );
}
