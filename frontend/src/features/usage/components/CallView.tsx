import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import type { CallLogs, Row } from "@/types";
import { formatNumber, parseDynamic, shortTime } from "@/features/usage/lib/format";

interface Props {
  correlation: string;
  onAudit: (correlation: string) => void;
}

const EDGE_FIELDS: [string, string][] = [
  ["Api", "API"], ["Status", "Status"], ["AuthOutcome", "Sign-in"], ["AuthFailureReason", "Sign-in failure"], ["TokenKind", "Token"],
  ["AppName", "App"], ["UserUpn", "User"], ["ExchangeMode", "Token exchange"], ["ExchangeOutcome", "Exchange result"],
  ["EntraErrorCode", "Entra error"], ["AuthzDecision", "Decision"], ["AuthzRule", "Rule"], ["Resource", "Resource"],
  ["PromptTokens", "Prompt tokens"], ["CachedTokens", "Cached tokens"], ["CompletionTokens", "Completion tokens"],
  ["ReasoningTokens", "Reasoning tokens"], ["TotalTokens", "Total tokens"], ["RemainingTokens", "Token budget left"], ["DurationMs", "Duration (ms)"],
];
const GATEWAY_FIELDS: [string, string][] = [
  ["Outcome", "Outcome"], ["DenyStep", "Refused at"], ["McpMethod", "MCP method"], ["Tool", "Tool"], ["ToolClass", "Class"],
  ["Redactions", "Redactions"], ["UpstreamStatus", "Upstream status"], ["CaptureTo", "Capture went to"], ["DurationMs", "Duration (ms)"],
];

function Fields({ row, fields }: { row: Row; fields: [string, string][] }) {
  const shown = fields.filter(([key]) => row[key] !== null && row[key] !== undefined && row[key] !== "");
  return (
    <dl className="meta">
      {shown.map(([key, label]) => (
        <span key={key} className="contents">
          <dt>{label}</dt>
          <dd className="mono">{typeof row[key] === "number" ? formatNumber(row[key]) : String(row[key])}</dd>
        </span>
      ))}
    </dl>
  );
}

/** Everything the logs hold about one call: APIM's edge row, the gateway's verdicts and the evidence blobs (never their content). */
export function CallView({ correlation, onAudit }: Props) {
  const [logs, setLogs] = useState<CallLogs | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setLogs(null);
    setError("");
    get<CallLogs>(`/api/usage/call/${encodeURIComponent(correlation)}`)
      .then(setLogs)
      .catch((problem: unknown) => setError(problem instanceof Error ? problem.message : String(problem)));
  }, [correlation]);

  if (error) return <div className="msg err">{error}</div>;
  if (!logs) return <p className="faint small-text">Reading the logs…</p>;
  const edge = logs.sections.edge?.[0];
  const gateway = logs.sections.gateway?.[0];
  const evidence = logs.sections.evidence ?? [];
  const steps = gateway ? parseDynamic(gateway.Steps) : {};
  const findings = gateway ? parseDynamic(gateway.PolicyFindings) : {};
  return (
    <div className="call-view">
      <div className="label">Call</div>
      <p className="mono small-text">{correlation}</p>
      <button className="ghost small" onClick={() => onAudit(correlation)}>Show its records on the Audit tab</button>
      {Object.entries(logs.errors).map(([name, text]) => <div key={name} className="msg err">{name}: {text}</div>)}
      {!edge && !gateway && evidence.length === 0 && (
        <p className="faint small-text">Nothing logged yet. Rows arrive a few minutes after the call.</p>
      )}
      {edge && (
        <>
          <div className="label">APIM · {shortTime(edge.TimeGenerated)}</div>
          <Fields row={edge} fields={EDGE_FIELDS} />
        </>
      )}
      {gateway && (
        <>
          <div className="label">mcp-gateway</div>
          <Fields row={gateway} fields={GATEWAY_FIELDS} />
          {Object.keys(steps).length > 0 && (
            <ol className="steps">
              {Object.entries(steps).map(([step, outcome]) => (
                <li key={step}><span className="mono">{step}</span> <span className="faint">{String(outcome)}</span></li>
              ))}
            </ol>
          )}
          {Object.keys(findings).length > 0 && (
            <p className="small-text warn-text">Policy findings: {Object.entries(findings).map(([k, v]) => `${k} ${String(v)}`).join(", ")}</p>
          )}
        </>
      )}
      {evidence.length > 0 && (
        <>
          <div className="label">Evidence ({evidence.length} blobs, immutable)</div>
          <ul className="evidence">
            {evidence.map((blob) => (
              <li key={String(blob.BlobName)}>
                <b>{String(blob.Phase)}</b>{blob.Status ? ` ${blob.Status}` : ""}{blob.ViaOutbox === true ? " · via outbox" : ""}
                <span className="mono small-text faint block">{String(blob.BlobName)}</span>
                {blob.Sha256 && <span className="mono small-text faint block">sha256 {String(blob.Sha256).slice(0, 16)}… · {formatNumber(blob.Bytes)} bytes</span>}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
