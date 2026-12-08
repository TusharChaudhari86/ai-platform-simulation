import { useCallback, useEffect, useState } from "react";
import { get } from "@/lib/api";
import type { Row, UsageState } from "@/types";
import { BarList } from "@/features/usage/components/BarList";
import { CallView } from "@/features/usage/components/CallView";
import { appLabel, formatNumber, requestOutcome, requestTone, shortTime, tileTone, toBars, userLabel, WINDOWS } from "@/features/usage/lib/format";

const POLL_MS = 60_000;

interface Props {
  initialCorrelation?: string;
  onAudit: (correlation: string) => void;
}

/** Tokens, sign-ins and access decisions as Log Analytics holds them (the Aiplat*() functions), a few minutes behind. */
export function UsageTab({ initialCorrelation = "", onAudit }: Props) {
  const [state, setState] = useState<UsageState | null>(null);
  const [minutes, setMinutes] = useState(1440);
  const [selected, setSelected] = useState(initialCorrelation);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setState(await get<UsageState>(`/api/usage?minutes=${minutes}`));
      setError("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    } finally {
      setLoading(false);
    }
  }, [minutes]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => document.visibilityState === "visible" && void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  if (!state) return <div className="empty-state">{error || "Querying Log Analytics…"}</div>;
  if (!state.configured) return <div className="empty-state">{state.message}</div>;

  const s = state.sections;
  const missing = Number(s.missing?.[0]?.Missing ?? 0);
  return (
    <div className="usage">
      <main>
        <div className="toolbar">
          <h2>Usage</h2>
          <span className="crumb faint mono">{state.environment} · Log Analytics</span>
          <span className="spacer" />
          <select aria-label="Time window" value={minutes} onChange={(event) => setMinutes(Number(event.target.value))}>
            {WINDOWS.map(([value, label]) => <option key={value} value={value}>Last {label}</option>)}
          </select>
          <button className="ghost small" onClick={() => void load()} disabled={loading}>{loading ? "Refreshing…" : "Refresh"}</button>
        </div>
        {[...Object.entries(state.errors).map(([name, text]) => `${name}: ${text}`), ...(error ? [error] : [])].map((text) => (
          <div key={text} className="msg err banner">{text}</div>
        ))}
        <div className="scroll usage-body">
          <div className="tiles">
            {(s.tiles ?? []).map((tile) => {
              const value = Number(tile.Value ?? 0);
              return (
                <div key={String(tile.Metric)} className={`tile ${tileTone(String(tile.Metric), value)}`}>
                  <span className="tile-value">{formatNumber(value)}</span>
                  <span className="tile-label">{String(tile.Metric)}</span>
                </div>
              );
            })}
          </div>
          <div className="panels">
            <BarList title="Tokens by model" unit="tokens" bars={toBars(s.tokens_by_model, "Label", "Tokens")} empty="No LLM calls in this window." />
            <BarList title="Authentication failures" unit="failures" bars={toBars(s.auth_failures, "Label", "Count")} empty="No failed sign-ins or token exchanges." />
            <BarList title="Denials by rule" unit="denials" bars={toBars(s.denials, "Label", "Count")} empty="Nothing denied." />
          </div>
          <TokenTable rows={s.tokens ?? []} />
          <McpTable rows={s.mcp_tools ?? []} />
          <RecentTable rows={s.recent ?? []} selected={selected} onPick={setSelected} />
          <Health rows={s.health ?? []} missing={missing} />
        </div>
      </main>
      <aside>
        {selected ? (
          <CallView correlation={selected} onAudit={onAudit} />
        ) : (
          <>
            <h3>Call</h3>
            <p className="faint small-text">Pick a request to see everything logged about it: APIM's decision, the gateway's steps and the evidence blobs.</p>
            <p className="note">
              Rows come from the Aiplat*() functions in the zone workspace, the same ones the workbook uses. Each request has exactly one APIM row;
              tokens are APIM's count. Evidence content is never shown here, only its blob names and hashes.
            </p>
          </>
        )}
      </aside>
    </div>
  );
}

function TokenTable({ rows }: { rows: Row[] }) {
  const priced = rows.some((row) => Number(row.CostUsd ?? 0) > 0);
  return (
    <section className="panel wide">
      <h3>Token usage by app, user and model</h3>
      <table className="usage-table">
        <thead>
          <tr>
            <th>App</th><th>User</th><th>Model</th><th className="n">Calls</th><th className="n">Prompt</th><th className="n">Cached</th>
            <th className="n">Completion</th><th className="n">Reasoning</th><th className="n">Total</th><th className="n">429s</th>{priced && <th className="n">USD</th>}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr className="no-hover"><td className="empty" colSpan={11}>No LLM calls in this window.</td></tr>}
          {rows.map((row) => (
            <tr key={`${row.App}/${row.User}/${row.Model}`} className="no-hover">
              <td>{appLabel(row)}</td>
              <td className="mono small-text">{userLabel(row)}</td>
              <td className="mono small-text">{String(row.Model ?? "")}</td>
              {["Calls", "Prompt", "Cached", "Completion", "Reasoning", "Total", "Throttled"].map((key) => (
                <td key={key} className="n mono">{formatNumber(row[key])}</td>
              ))}
              {priced && <td className="n mono">{formatNumber(row.CostUsd)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      {!priced && rows.length > 0 && <p className="faint small-text">Cost is blank until model prices are set (ai_platform model_prices).</p>}
    </section>
  );
}

function McpTable({ rows }: { rows: Row[] }) {
  return (
    <section className="panel wide">
      <h3>MCP tool calls</h3>
      <table className="usage-table">
        <thead>
          <tr><th>Server</th><th>Tool</th><th>Class</th><th className="n">Calls</th><th className="n">Denied</th><th className="n">Redactions</th><th className="n">p95 ms</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr className="no-hover"><td className="empty" colSpan={7}>No tool calls through mcp-gateway in this window.</td></tr>}
          {rows.map((row) => (
            <tr key={`${row.Server}/${row.Tool}`} className="no-hover">
              <td className="mono small-text">{String(row.Server ?? "")}</td>
              <td className="mono small-text">{String(row.Tool ?? "")}</td>
              <td>{String(row.ToolClass ?? "")}</td>
              {["Calls", "Denied", "Redactions", "P95Ms"].map((key) => <td key={key} className="n mono">{formatNumber(row[key])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function RecentTable({ rows, selected, onPick }: { rows: Row[]; selected: string; onPick: (id: string) => void }) {
  return (
    <section className="panel wide">
      <h3>Latest requests</h3>
      <table className="usage-table">
        <thead>
          <tr><th>Time</th><th>API</th><th>Target</th><th className="n">Status</th><th>Outcome</th><th>App</th><th>User</th><th className="n">Tokens</th><th>Correlation</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr className="no-hover"><td className="empty" colSpan={9}>No requests in this window.</td></tr>}
          {rows.map((row) => {
            const id = String(row.CorrelationId ?? "");
            return (
              <tr key={id} className={id === selected ? "selected" : ""} onClick={() => onPick(id)}>
                <td className="mono nowrap small-text">{shortTime(row.TimeGenerated)}</td>
                <td>{String(row.Api ?? "")}</td>
                <td className="mono small-text">{String(row.Target ?? "")}{row.Tool ? ` / ${row.Tool}` : ""}</td>
                <td className="n mono">{String(row.Status ?? "")}</td>
                <td><span className={`badge outcome ${requestTone(row)}`}>{requestOutcome(row)}</span></td>
                <td className="small-text">{String(row.App || "")}</td>
                <td className="mono small-text ellipsis">{String(row.User || "")}</td>
                <td className="n mono">{formatNumber(row.TotalTokens)}</td>
                <td className="mono small-text">{id.slice(0, 8)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

function Health({ rows, missing }: { rows: Row[]; missing: number }) {
  return (
    <section className="panel wide">
      <h3>Log pipeline</h3>
      <p className="small-text">
        {missing === 0 ? <span className="ok-text">Every APIM request has its log row.</span> : <span className="warn-text">{missing} APIM request(s) older than 10 minutes have no log row.</span>}
      </p>
      <table className="usage-table">
        <thead>
          <tr><th>Hub</th><th>Last report</th><th className="n">Read</th><th className="n">Rows</th><th className="n">Evidence</th><th className="n">Quarantined</th><th className="n">Replayed</th><th className="n">Lag s</th><th>Last error</th></tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr className="no-hover"><td className="empty" colSpan={9}>log-ingest has not reported in this window.</td></tr>}
          {rows.map((row) => (
            <tr key={String(row.Hub)} className="no-hover">
              <td className="mono small-text">{String(row.Hub)}</td>
              <td className="mono small-text">{shortTime(row.TimeGenerated)}</td>
              {["Read", "Ingested", "EvidenceWritten", "Quarantined", "OutboxReplayed", "MaxLagSeconds"].map((key) => <td key={key} className="n mono">{formatNumber(row[key])}</td>)}
              <td className="small-text warn-text">{String(row.LastError || "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
