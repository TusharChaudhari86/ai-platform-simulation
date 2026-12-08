import { hubLabel, phaseTone, shortTime, SOURCE_LABELS } from "@/features/audit/lib/format";
import type { AuditEvent } from "@/types";

export const eventKey = (event: AuditEvent): string => `${event.hub}/${event.partition}/${event.sequence}`;

interface Props {
  events: AuditEvent[];
  selected: string;
  onPick: (key: string) => void;
  onCorrelation: (id: string) => void;
}

/** One row per stored event, newest first. Click a row for its body; click an ID to see only that call. */
export function AuditTable({ events, selected, onPick, onCorrelation }: Props) {
  return (
    <div className="scroll">
      <table className="audit-table">
        <thead>
          <tr>
            <th>Time</th>
            <th>Hub</th>
            <th>Written by</th>
            <th>Phase</th>
            <th>Target</th>
            <th>Caller</th>
            <th>What</th>
            <th>Correlation</th>
          </tr>
        </thead>
        <tbody>
          {events.length === 0 && (
            <tr className="no-hover">
              <td className="empty" colSpan={8}>No events in this window. Run a call on the Flow tab; it shows up here within seconds.</td>
            </tr>
          )}
          {events.map((event) => (
            <tr key={eventKey(event)} className={eventKey(event) === selected ? "selected" : ""} onClick={() => onPick(eventKey(event))}>
              <td className="mono nowrap" title={event.enqueued_at}>{shortTime(event.enqueued_at)}</td>
              <td><span className="badge hub">{hubLabel(event.hub)}</span></td>
              <td className={`src ${event.source}`}>{SOURCE_LABELS[event.source]}</td>
              <td>
                <span className={`badge phase ${phaseTone(event)}`}>{event.phase ?? "?"}{event.status ? ` ${event.status}` : ""}</span>
              </td>
              <td className="mono small-text ellipsis" title={event.target ?? ""}>{event.target}</td>
              <td className="mono small-text ellipsis" title={event.caller}>{event.caller}</td>
              <td className="ellipsis summary" title={event.summary}>{event.summary}</td>
              <td>
                {event.correlation_id && (
                  <button className="ghost small mono" title={`Show only this call: ${event.correlation_id}`}
                    onClick={(click) => { click.stopPropagation(); onCorrelation(event.correlation_id ?? ""); }}>
                    {event.correlation_id.slice(0, 8)}
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
