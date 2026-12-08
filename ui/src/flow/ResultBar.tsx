import type { FlowResult } from "@/types";

/** What the frontend got back from APIM for this run. */
export function ResultBar({ result, onAudit }: { result: FlowResult; onAudit?: (correlation: string) => void }) {
  return (
    <div className={`result-bar ${result.ok ? "ok" : "fail"}`}>
      <span className="status">{result.status}</span>
      <span className="result-text">{result.ok ? result.answer : result.message || "Refused"}</span>
      <span className="spacer" />
      {result.gov_steps && (
        <span className="faint mono gov" title={`x-gov-steps from mcp-gateway: ${result.gov_steps}`}>
          gateway: {result.gov_steps.split(";").length} steps
        </span>
      )}
      <span className="faint mono">{result.ms} ms</span>
      {result.correlation_id && <span className="faint mono" title="x-correlation-id: the same ID at every hop">id {result.correlation_id.slice(0, 8)}</span>}
      {result.correlation_id && onAudit && (
        <button className="small" title="Open the Audit tab filtered to this call's records" onClick={() => onAudit(result.correlation_id ?? "")}>
          Audit records
        </button>
      )}
    </div>
  );
}
