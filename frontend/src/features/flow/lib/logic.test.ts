import { describe, expect, it } from "vitest";
import { checkStates, edgeStates, heldTokens } from "@/features/flow/lib/derive";
import { edgeLine, exitPoint, NODES, payloadLabel, pointOnPath } from "@/features/flow/lib/layout";
import { duration, seek, START, tick, travel } from "@/features/flow/lib/player";
import type { NodeId, Step, TokenKind } from "@/types";

const step = (id: string, path: NodeId[], tokens: TokenKind[] = [], outcome: Step["outcome"] = "ok"): Step => ({
  id, title: id, detail: "", path, tokens, outcome, observed: true,
});

const STEPS = [
  step("E2", ["frontend", "apim"], ["user"]),
  step("E4", ["apim"]),
  step("E9", ["apim", "gateway"], ["server"]),
  step("E10", ["gateway"]),
  step("E11", ["server", "gateway", "apim", "frontend"]),
];

describe("layout", () => {
  it("leaves a box on its edge, towards the other node", () => {
    expect(exitPoint(NODES.user, NODES.frontend)).toEqual({ x: NODES.user.x + NODES.user.w / 2, y: NODES.user.y });
  });

  it("draws an edge between the two box edges, not the centres", () => {
    const [from, to] = edgeLine("user", "frontend");
    expect(from.x).toBeGreaterThan(NODES.user.x);
    expect(to.x).toBeLessThan(NODES.frontend.x);
  });

  it("moves along a path hop by hop", () => {
    const path: NodeId[] = ["server", "gateway", "apim"];
    expect(pointOnPath(path, 0)).toEqual(edgeLine("server", "gateway")[0]);
    expect(pointOnPath(path, 0.5)).toEqual(edgeLine("gateway", "apim")[0]);
    expect(pointOnPath(path, 1)).toEqual(edgeLine("gateway", "apim")[1]);
  });

  it("stays on the node for a check", () => {
    expect(pointOnPath(["apim"], 0.4)).toEqual({ x: NODES.apim.x, y: NODES.apim.y });
  });

  it("labels what travels without a token", () => {
    expect(payloadLabel(step("E2", ["frontend", "apim"]))).toBe("request");
    expect(payloadLabel(step("E11", ["apim", "frontend"]))).toBe("response");
    expect(payloadLabel(step("E11", ["frontend", "user"]))).toBe("result");
    expect(payloadLabel(step("401", ["apim", "frontend"], [], "fail"))).toBe("401");
    expect(payloadLabel(step("G4", ["gateway", "keyvault"]))).toBe("key request");
  });
});

describe("player", () => {
  it("does nothing while paused", () => {
    expect(tick(START, 500, STEPS, 1)).toBe(START);
  });

  it("advances within a step, then to the next", () => {
    const playing = { ...START, playing: true };
    const half = tick(playing, duration(STEPS[0] as Step) / 2, STEPS, 1);
    expect(half).toEqual({ index: 0, progress: 0.5, playing: true });
    expect(tick(half, duration(STEPS[0] as Step), STEPS, 1)).toEqual({ index: 1, progress: 0, playing: true });
  });

  it("plays faster at a higher speed", () => {
    const playing = { ...START, playing: true };
    expect(tick(playing, 100, STEPS, 2).progress).toBeCloseTo(tick(playing, 200, STEPS, 1).progress);
  });

  it("stops, finished, on the last step", () => {
    expect(tick({ index: 4, progress: 0.9, playing: true }, 60_000, STEPS, 1)).toEqual({ index: 4, progress: 1, playing: false });
  });

  it("gives longer paths more time", () => {
    expect(duration(STEPS[4] as Step)).toBeGreaterThan(duration(STEPS[0] as Step));
  });

  it("arrives before the step ends, so it can be read", () => {
    expect(travel(0)).toBe(0);
    expect(travel(0.65)).toBe(1);
    expect(travel(1)).toBe(1);
  });

  it("seeks inside the list", () => {
    expect(seek(99, STEPS)).toEqual({ index: 4, progress: 1, playing: false });
    expect(seek(-1, STEPS).index).toBe(0);
  });
});

describe("derive", () => {
  it("shows each check as pending, active, then its outcome", () => {
    expect(checkStates(STEPS, { index: 0, progress: 0.2, playing: true }, ["E4"])).toEqual({ E4: "pending" });
    expect(checkStates(STEPS, { index: 1, progress: 0.2, playing: true }, ["E4"])).toEqual({ E4: "active" });
    expect(checkStates(STEPS, { index: 2, progress: 0, playing: true }, ["E4"])).toEqual({ E4: "ok" });
  });

  it("follows a check that spans several steps, and marks it failed if one failed", () => {
    const g4 = [step("G4", ["gateway", "keyvault"]), step("G4", ["keyvault", "gateway"], ["key"])];
    expect(checkStates(g4, { index: 1, progress: 0.3, playing: true }, ["G4"])).toEqual({ G4: "active" });
    expect(checkStates(g4, { index: 1, progress: 1, playing: false }, ["G4"])).toEqual({ G4: "ok" });
    const failed = [step("G4", ["gateway", "keyvault"], [], "fail"), step("502", ["gateway", "apim"], [], "fail")];
    expect(checkStates(failed, { index: 1, progress: 0, playing: true }, ["G4"])).toEqual({ G4: "fail" });
  });

  it("separates the edge in use from edges already travelled", () => {
    const { visited, active } = edgeStates(STEPS, { index: 2, progress: 0.3, playing: true });
    expect([...visited]).toEqual(["apim~frontend"]);
    expect([...active]).toEqual(["apim~gateway"]);
  });

  it("flags a failing step", () => {
    const failing = [step("E4", ["apim"], [], "fail")];
    expect(edgeStates(failing, START).failed).toBe(true);
  });

  it("keeps a token where it was delivered: the user token ends at APIM", () => {
    const held = heldTokens(STEPS, { index: 2, progress: 1, playing: false });
    expect(held.apim).toEqual(["user"]);
    expect(held.gateway).toEqual(["server"]);
  });

  it("keeps records at Event Hubs and the key at the gateway", () => {
    const steps = [step("G1", ["gateway", "audit"], ["record"]), step("G4", ["keyvault", "gateway"], ["key"])];
    const held = heldTokens(steps, { index: 1, progress: 1, playing: false });
    expect(held.audit).toEqual(["record"]);
    expect(held.gateway).toEqual(["key"]);
  });

  it("holds nothing before a step has finished", () => {
    expect(heldTokens(STEPS, { index: 0, progress: 0.5, playing: true })).toEqual({});
  });
});

describe("heldTokens at Entra", () => {
  it("shows nothing on Entra: it issues tokens and keeps none", () => {
    const steps = [step("E8", ["apim", "entra"], ["user", "identity"])];
    expect(heldTokens(steps, { index: 0, progress: 1, playing: false })).toEqual({});
  });
});

describe("token values", () => {
  it("shortens a token for a moving chip without its signature", async () => {
    const { shortValue } = await import("@/features/flow/lib/tokens");
    expect(shortValue({ header: "eyJ0eXAiOiJKV1Qi", payload: "eyJhdWQiOiJhcGkifQabcdef", signature_chars: 342 })).toBe("eyJ0eXAi…abcdef.•••");
    expect(shortValue(undefined)).toBe("");
  });
});

describe("chip values", () => {
  it("summarises secrets and records, never shows a key", async () => {
    const { chipValue } = await import("@/features/flow/lib/tokens");
    expect(chipValue({ label: "Server key", claims: { chars: 64, sha256: "abc123def456" } })).toBe("secret, sha256:abc123def456");
    expect(chipValue({ label: "Audit records", claims: { records: ["request to evh", "response to evh"] } })).toBe("2 record(s) to Event Hubs");
    expect(chipValue(undefined)).toBe("");
  });
});
