import { eventKey } from "@/features/audit/components/AuditTable";
import { callTrail, hubLabel, KIND_LABELS, phaseTone, shortTime, SOURCE_LABELS } from "@/features/audit/lib/format";
import type { AuditEvent } from "@/types";

interface Props {
  event: AuditEvent | null;
  events: AuditEvent[];
  onPick: (key: string) => void;
  onUsage: (correlation: string) => void;
}

/** The picked event: where it is stored, the other records of the same call, and the body exactly as stored. */
export function AuditDetail({ event, events, onPick, onUsage }: Props) {
  if (!event) {
    return (
      <aside>
        <h3>Event</h3>
        <p className="faint small-text">Pick a row to see the record as stored in Event Hubs.</p>
        <p className="note">
          mcp-gateway captures every request in full before any check, then the refusal or the response (plan D7), and adds one call
          event with each step's verdict. APIM adds one edge event per request (sign-in, decision, tokens) on the hub of its path, and
          grant_access.py logs access changes. All share APIM's correlation ID, so one call's records line up here.
        </p>
      </aside>
    );
  }
  const trail = callTrail(events, event.correlation_id);
  return (
    <aside className="audit-detail">
      <h3>{SOURCE_LABELS[event.source]} · {event.phase ?? "event"}{event.status ? ` ${event.status}` : ""}</h3>
      <dl className="meta">
        <dt>Hub</dt><dd className="mono">{event.hub}</dd>
        <dt>Stored</dt><dd className="mono">partition {event.partition}, sequence {event.sequence}</dd>
        <dt>Enqueued</dt><dd className="mono">{event.enqueued_at}</dd>
        <dt>Size</dt><dd className="mono">{event.size.toLocaleString()} bytes</dd>
        <dt>Record</dt><dd>{KIND_LABELS[event.kind] ?? event.kind}</dd>
        {event.correlation_id && <><dt>Correlation</dt><dd className="mono">{event.correlation_id}</dd></>}
      </dl>
      {event.correlation_id && event.source !== "access" && (
        <button className="ghost small" onClick={() => onUsage(event.correlation_id ?? "")}>Show this call on the Usage tab</button>
      )}
      {trail.length > 1 && (
        <>
          <div className="label">This call ({trail.length} records)</div>
          <ol className="trail">
            {trail.map((step) => (
              <li key={eventKey(step)} className={eventKey(step) === eventKey(event) ? "current" : ""} onClick={() => onPick(eventKey(step))}>
                <span className="mono faint">{shortTime(step.enqueued_at)}</span>
                <span className={`badge phase ${phaseTone(step)}`}>{step.phase}{step.status ? ` ${step.status}` : ""}</span>
                <span className="small-text">{SOURCE_LABELS[step.source]} · {hubLabel(step.hub)}</span>
              </li>
            ))}
          </ol>
        </>
      )}
      <div className="label">Body as stored{event.cut ? " (cut)" : ""}</div>
      <pre className="json">{event.body !== null ? JSON.stringify(event.body, null, 2) : event.text}</pre>
    </aside>
  );
}
