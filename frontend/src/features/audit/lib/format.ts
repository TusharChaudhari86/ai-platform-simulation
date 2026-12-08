import type { AuditEvent, AuditSource } from "@/types";

export interface AuditFilter {
  hub: string; // a hub name or "all"
  source: AuditSource | "all";
  text: string;
}

export const WINDOWS: [number, string][] = [
  [15, "15 min"],
  [60, "1 hour"],
  [360, "6 hours"],
  [1440, "1 day"],
];

/** Events matching the filter, order kept (newest first from the server). */
export function filterEvents(events: AuditEvent[], filter: AuditFilter): AuditEvent[] {
  const text = filter.text.trim().toLowerCase();
  return events.filter(
    (event) =>
      (filter.hub === "all" || event.hub === filter.hub) &&
      (filter.source === "all" || event.source === filter.source) &&
      (!text || [event.correlation_id, event.summary, event.caller, event.target, event.client_app].some((field) => field?.toLowerCase().includes(text))),
  );
}

/** Every record of one call (gateway and APIM share the correlation ID), oldest first. */
export function callTrail(events: AuditEvent[], correlation: string | null): AuditEvent[] {
  if (!correlation) return [];
  return [...events.filter((event) => event.correlation_id === correlation)].sort((a, b) => a.enqueued_at.localeCompare(b.enqueued_at) || a.sequence - b.sequence);
}

const HUB_LABELS: Record<string, string> = { "evh-mcp-exchanges": "MCP", "evh-llm-requests": "LLM" };

export const hubLabel = (hub: string): string => HUB_LABELS[hub] ?? hub;

export type Tone = "good" | "bad" | "neutral";

export function phaseTone(event: AuditEvent): Tone {
  if (event.phase === "refused" || event.phase === "denied" || event.phase === "error" || (event.status ?? 0) >= 400) return "bad";
  if (event.phase === "response" || event.phase === "edge" || event.phase === "call") return "good";
  return "neutral";
}

export const shortTime = (iso: string): string => new Date(iso).toLocaleTimeString([], { hour12: false });

export const SOURCE_LABELS: Record<AuditSource, string> = { gateway: "mcp-gateway", apim: "APIM", access: "grant_access", unknown: "other" };

/** What kind of record, as the logging plan names it. */
export const KIND_LABELS: Record<string, string> = {
  capture: "capture (full content)",
  call: "gateway call (verdicts, no content)",
  edge: "APIM edge event",
  access: "access change",
  legacy: "before the logging plan",
  unknown: "unknown",
};
