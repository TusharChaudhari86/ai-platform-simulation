import type { Row } from "@/types";

export const WINDOWS: [number, string][] = [
  [60, "1 hour"],
  [360, "6 hours"],
  [1440, "1 day"],
  [10080, "7 days"],
];

/** 1234 -> "1,234"; 1234567 -> "1.2M". Empty for null. */
export function formatNumber(value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value);
  if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (Math.abs(n) >= 100_000) return `${Math.round(n / 1000)}k`;
  return n.toLocaleString(undefined, { maximumFractionDigits: 4 });
}

/** Dynamic columns arrive as JSON text from Log Analytics. */
export function parseDynamic(value: unknown): Record<string, unknown> {
  if (value && typeof value === "object") return value as Record<string, unknown>;
  if (typeof value !== "string" || !value.trim()) return {};
  try {
    const parsed: unknown = JSON.parse(value);
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

export interface Bar {
  label: string;
  value: number;
  share: number; // 0..1 of the largest
}

/** Rows of (label, value) as bars scaled to the largest, largest first. */
export function toBars(rows: Row[] | undefined, labelKey: string, valueKey: string, limit = 8): Bar[] {
  const items = (rows ?? [])
    .map((row) => ({ label: String(row[labelKey] ?? "") || "(none)", value: Number(row[valueKey] ?? 0) }))
    .filter((item) => Number.isFinite(item.value) && item.value > 0)
    .sort((a, b) => b.value - a.value)
    .slice(0, limit);
  const top = items[0]?.value ?? 0;
  return items.map((item) => ({ ...item, share: top ? item.value / top : 0 }));
}

export type Tone = "good" | "bad" | "warn" | "neutral";

/** One request's outcome: sign-in failed, refused, failed upstream, or fine. */
export function requestTone(row: Row): Tone {
  if (row.AuthOutcome === "failure" || row.AuthzDecision === "deny" || row.GatewayOutcome === "deny") return "bad";
  if (Number(row.Status ?? 0) >= 400) return "warn";
  return "good";
}

export function requestOutcome(row: Row): string {
  if (row.AuthOutcome === "failure") return `sign-in: ${row.AuthFailureReason || "failed"}`;
  if (row.AuthzDecision === "deny") return `denied: ${row.AuthzRule}`;
  if (row.GatewayOutcome === "deny") return "denied by gateway";
  return row.AuthzRule ? `allowed: ${row.AuthzRule}` : String(row.AuthOutcome ?? "");
}

/** Metric names that are problems when above zero. */
const ALERTING = new Set(["Errors", "Sign-in failures", "Denied at APIM", "Calls without full evidence"]);

export const tileTone = (metric: string, value: number): Tone => (ALERTING.has(metric) && value > 0 ? "warn" : "neutral");

export const shortTime = (iso: unknown): string =>
  typeof iso === "string" && iso ? new Date(iso).toLocaleString([], { hour12: false, month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";

/** Who called: no app means the token was missing or invalid, so nobody signed in. */
export const appLabel = (row: Row): string => (row.App ? String(row.App) : "(not signed in)");

export const userLabel = (row: Row): string => (row.User ? String(row.User) : row.App ? "app only" : "");
