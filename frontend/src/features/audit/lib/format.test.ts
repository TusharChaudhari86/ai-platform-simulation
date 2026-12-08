import { describe, expect, it } from "vitest";
import { callTrail, filterEvents, hubLabel, phaseTone, shortTime } from "@/features/audit/lib/format";
import type { AuditEvent } from "@/types";

const event = (over: Partial<AuditEvent>): AuditEvent => ({
  hub: "evh-mcp-exchanges", partition: "0", sequence: 1, enqueued_at: "2026-12-03T11:55:00+00:00", size: 10,
  source: "gateway", kind: "capture", correlation_id: "c-1", phase: "request", status: null, target: "platform-tools", path: "mcp",
  caller: "", client_app: "frontend", summary: "tools/call search_runbooks", body: {}, text: null, cut: false, ...over,
});

const EVENTS = [
  event({ sequence: 3, enqueued_at: "2026-12-03T11:58:00+00:00", phase: "response", status: 200, caller: "user u1" }),
  event({ sequence: 2, hub: "evh-llm-requests", source: "apim", correlation_id: "c-2", phase: "response", summary: "POST /llm/openai/v1/chat/completions, 21 tokens" }),
  event({ sequence: 1 }),
];

describe("filterEvents", () => {
  it("keeps everything with no filter", () => {
    expect(filterEvents(EVENTS, { hub: "all", source: "all", text: "" })).toHaveLength(3);
  });
  it("filters by hub and source", () => {
    expect(filterEvents(EVENTS, { hub: "evh-llm-requests", source: "all", text: "" }).map((e) => e.sequence)).toEqual([2]);
    expect(filterEvents(EVENTS, { hub: "all", source: "gateway", text: "" }).map((e) => e.sequence)).toEqual([3, 1]);
  });
  it("matches text in the correlation ID, summary, caller and target, ignoring case", () => {
    expect(filterEvents(EVENTS, { hub: "all", source: "all", text: "C-2" }).map((e) => e.sequence)).toEqual([2]);
    expect(filterEvents(EVENTS, { hub: "all", source: "all", text: "runbooks" }).map((e) => e.sequence)).toEqual([3, 1]);
    expect(filterEvents(EVENTS, { hub: "all", source: "all", text: "u1" }).map((e) => e.sequence)).toEqual([3]);
  });
});

describe("callTrail", () => {
  it("lists every record of one call, oldest first", () => {
    expect(callTrail(EVENTS, "c-1").map((e) => e.sequence)).toEqual([1, 3]);
  });
  it("is empty without a correlation ID", () => {
    expect(callTrail(EVENTS, null)).toEqual([]);
  });
});

describe("labels", () => {
  it("names the hub by what it carries", () => {
    expect(hubLabel("evh-mcp-exchanges")).toBe("MCP");
    expect(hubLabel("evh-llm-requests")).toBe("LLM");
    expect(hubLabel("evh-other")).toBe("evh-other");
  });
  it("colours each phase", () => {
    expect(phaseTone(event({ phase: "refused", status: 403 }))).toBe("bad");
    expect(phaseTone(event({ phase: "error" }))).toBe("bad");
    expect(phaseTone(event({ phase: "response", status: 502 }))).toBe("bad");
    expect(phaseTone(event({ phase: "response", status: 200 }))).toBe("good");
    expect(phaseTone(event({ phase: "request" }))).toBe("neutral");
  });
  it("shows local time to the second", () => {
    expect(shortTime("2026-12-03T11:55:07.123+00:00")).toMatch(/^\d{2}:\d{2}:\d{2}$/);
  });
});

describe("logging plan events", () => {
  it("denied edge and call events read as bad, allowed ones as good", () => {
    expect(phaseTone(event({ kind: "edge", phase: "denied", status: 403 }))).toBe("bad");
    expect(phaseTone(event({ kind: "edge", phase: "edge", status: 200 }))).toBe("good");
    expect(phaseTone(event({ kind: "call", phase: "call", status: 200 }))).toBe("good");
  });

  it("filters access changes by source", () => {
    const access = event({ source: "access", kind: "access", phase: "add", correlation_id: "c-9" });
    expect(filterEvents([...EVENTS, access], { hub: "all", source: "access", text: "" })).toEqual([access]);
  });
});
