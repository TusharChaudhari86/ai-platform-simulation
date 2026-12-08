import { useCallback, useEffect, useState } from "react";
import { get } from "@/lib/api";
import { AuditDetail } from "@/features/audit/components/AuditDetail";
import { AuditTable, eventKey } from "@/features/audit/components/AuditTable";
import { type AuditFilter, filterEvents, hubLabel, SOURCE_LABELS, WINDOWS } from "@/features/audit/lib/format";
import type { AuditSource, AuditState } from "@/types";

const POLL_MS = 3000;

interface Props {
  initialText?: string;
  onUsage: (correlation: string) => void;
}

/** What the audit hubs recorded: captures and call events by mcp-gateway, edge events by APIM, access changes. */
export function AuditTab({ initialText = "", onUsage }: Props) {
  const [state, setState] = useState<AuditState | null>(null);
  const [minutes, setMinutes] = useState(60);
  const [filter, setFilter] = useState<AuditFilter>({ hub: "all", source: "all", text: initialText });
  const [selected, setSelected] = useState("");
  const [live, setLive] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setState(await get<AuditState>(`/api/audit?minutes=${minutes}`));
      setError("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    }
  }, [minutes]);

  useEffect(() => {
    void load();
    if (!live) return;
    const timer = window.setInterval(() => document.visibilityState === "visible" && void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [load, live]);

  if (!state) return <div className="empty-state">{error || "Connecting to the audit hubs…"}</div>;
  if (!state.configured) return <div className="empty-state">{state.message}</div>;

  const shown = filterEvents(state.events, filter);
  const current = state.events.find((event) => eventKey(event) === selected) ?? null;
  const set = (change: Partial<AuditFilter>) => setFilter({ ...filter, ...change });
  return (
    <div className="audit">
      <main>
        <div className="toolbar">
          <h2>Audit</h2>
          <span className="count">{shown.length}</span>
          <span className="crumb faint mono">{state.namespace}</span>
          {state.hubs.map((hub) => (
            <span key={hub} className={`badge hub-status ${state.status[hub] ?? "connecting"}`} title={state.errors[hub] ?? `${hub}: ${state.status[hub]}`}>
              {hubLabel(hub)} {state.status[hub] ?? "connecting"}
            </span>
          ))}
          <span className="spacer" />
          <select aria-label="Time window" value={minutes} onChange={(event) => setMinutes(Number(event.target.value))}>
            {WINDOWS.map(([value, label]) => <option key={value} value={value}>Last {label}</option>)}
          </select>
          <select aria-label="Hub" value={filter.hub} onChange={(event) => set({ hub: event.target.value })}>
            <option value="all">All hubs</option>
            {state.hubs.map((hub) => <option key={hub} value={hub}>{hub}</option>)}
          </select>
          <select aria-label="Source" value={filter.source} onChange={(event) => set({ source: event.target.value as AuditSource | "all" })}>
            <option value="all">All sources</option>
            {(["gateway", "apim", "access"] as const).map((source) => <option key={source} value={source}>{SOURCE_LABELS[source]}</option>)}
          </select>
          <input type="search" placeholder="Correlation ID, tool, prompt…" aria-label="Filter events" value={filter.text} onChange={(event) => set({ text: event.target.value })} />
          <label className="live-toggle" title={`Refresh every ${POLL_MS / 1000} s`}>
            <input type="checkbox" checked={live} onChange={(event) => setLive(event.target.checked)} /> Live
          </label>
        </div>
        {[...Object.entries(state.errors).map(([hub, text]) => `${hub}: ${text}`), ...(error ? [error] : [])].map((text) => (
          <div key={text} className="msg err banner">{text}</div>
        ))}
        {state.truncated.length > 0 && <div className="msg warn banner">Only the newest events are kept for {state.truncated.join(", ")}; older ones are not shown.</div>}
        <AuditTable events={shown} selected={selected} onPick={setSelected} onCorrelation={(id) => set({ text: id })} />
      </main>
      <AuditDetail event={current} events={state.events} onPick={setSelected} onUsage={onUsage} />
    </div>
  );
}
