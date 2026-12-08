import { describe, expect, it } from "vitest";
import { BLACK_BOX, callerSees, edgeLine, insideBlackBox, NODES, SWAP_POINT } from "@/features/flow/lib/layout";
import { duration } from "@/features/flow/lib/player";
import { cargoFor, edgeTokens, flip, isSwapForward, swapAt, swapActive, swapMotion } from "@/features/flow/lib/swap";
import { TOKENS } from "@/features/flow/lib/tokens";
import type { NodeId, Step, TokenKind } from "@/types";

const step = (id: string, path: NodeId[], tokens: TokenKind[] = [], outcome: Step["outcome"] = "ok"): Step => ({
  id, title: id, detail: "", path, tokens, outcome, observed: true,
});

const CALL = [
  step("E2", ["frontend", "apim"], ["user"]),
  step("E4", ["apim"]),
  step("E8", ["apim", "entra"], ["user", "identity"]),
  step("E8", ["entra", "apim"], ["server"]),
  step("E9", ["apim", "gateway"], ["server"]),
  step("E11", ["gateway", "apim", "frontend"]),
];

describe("swapAt", () => {
  it("finds the forward step and the front token it replaces", () => {
    expect(swapAt(CALL, 4)).toEqual({ from: "user", to: "server" });
  });
  it("uses the app token when the frontend called as itself", () => {
    const app = CALL.map((s, i) => (i === 0 ? step("E2", ["frontend", "apim"], ["app"]) : s));
    expect(swapAt(app, 4)).toEqual({ from: "app", to: "server" });
  });
  it("is null on any other step", () => {
    expect(swapAt(CALL, 0)).toBeNull();
    expect(swapAt(CALL, 3)).toBeNull();
  });
  it("is null when the forward failed", () => {
    const failed = CALL.map((s, i) => (i === 4 ? { ...s, outcome: "fail" as const } : s));
    expect(swapAt(failed, 4)).toBeNull();
  });
});

describe("flip", () => {
  it("shows the front token before the flip, the server token after", () => {
    expect(flip(0)).toEqual({ showTo: false, scale: 1 });
    expect(flip(1)).toEqual({ showTo: true, scale: 1 });
  });
  it("squeezes to an edge halfway, then unfolds as the new token", () => {
    expect(flip(0.5).scale).toBeLessThan(0.05);
    expect(flip(0.4).showTo).toBe(false);
    expect(flip(0.6).showTo).toBe(true);
  });
});

describe("swapMotion", () => {
  it("travels to the swap point, stops there to flip, then goes on", () => {
    expect(swapMotion(0)).toEqual({ t: 0, phase: 0 });
    const arrived = swapMotion(0.3);
    expect(arrived.t).toBeCloseTo(0.5);
    expect(arrived.phase).toBe(0);
    const flipping = swapMotion(0.45);
    expect(flipping.t).toBeCloseTo(0.5);
    expect(flipping.phase).toBeGreaterThan(0.3);
    expect(flipping.phase).toBeLessThan(0.7);
    expect(swapMotion(0.6)).toEqual({ t: 0.5, phase: 1 });
    expect(swapMotion(0.9).t).toBeCloseTo(1);
    expect(swapMotion(1)).toEqual({ t: 1, phase: 1 });
  });
  it("never moves backwards", () => {
    const ts = Array.from({ length: 101 }, (_, i) => swapMotion(i / 100).t);
    expect(ts.every((t, i) => i === 0 || t >= (ts[i - 1] as number))).toBe(true);
  });
  it("gives the swap step more time than an ordinary hop", () => {
    const forward = step("E9", ["apim", "gateway"], ["server"]);
    expect(isSwapForward(forward)).toBe(true);
    expect(isSwapForward(step("E2", ["frontend", "apim"], ["user"]))).toBe(false);
    expect(duration(forward)).toBeGreaterThanOrEqual(2 * duration(step("E2", ["frontend", "apim"], ["user"])));
  });
});

describe("swapActive", () => {
  it("lights the swap point while APIM trades the token and while it forwards", () => {
    expect(CALL.map((_, i) => swapActive(CALL, i))).toEqual([false, false, true, true, true, false]);
  });
});

describe("edgeTokens", () => {
  it("colours each travelled edge by the last token carried on it", () => {
    const colours = edgeTokens(CALL, { index: 4, progress: 1, playing: false });
    expect(colours.get("apim~frontend")).toBe("user");
    expect(colours.get("apim~gateway")).toBe("server");
    expect(colours.get("apim~entra")).toBe("server");
  });
  it("ignores steps not played yet and steps without tokens", () => {
    const colours = edgeTokens(CALL, { index: 0, progress: 0.5, playing: true });
    expect(colours.get("apim~frontend")).toBe("user");
    expect(colours.has("apim~gateway")).toBe(false);
  });
});

describe("black box", () => {
  it("holds everything the caller cannot see", () => {
    for (const id of ["apim", "gateway", "server", "openai", "keyvault", "audit"] as NodeId[]) {
      expect(insideBlackBox(NODES[id]), id).toBe(true);
    }
  });
  it("keeps the sign-in line from the frontend to Entra outside", () => {
    const [from, to] = edgeLine("frontend", "entra");
    for (let i = 0; i <= 20; i++) {
      const point = { x: from.x + ((to.x - from.x) * i) / 20, y: from.y + ((to.y - from.y) * i) / 20 };
      expect(insideBlackBox(point)).toBe(false);
    }
  });
  it("leaves out the caller's side and Entra", () => {
    for (const id of ["user", "frontend", "entra"] as NodeId[]) {
      expect(insideBlackBox(NODES[id]), id).toBe(false);
    }
  });
  it("puts the swap point inside, exactly halfway between APIM and mcp-gateway", () => {
    const [apimExit, gatewayEntry] = edgeLine("apim", "gateway");
    expect(insideBlackBox(SWAP_POINT)).toBe(true);
    expect(SWAP_POINT.x).toBe((apimExit.x + gatewayEntry.x) / 2);
    expect(SWAP_POINT.y).toBe((apimExit.y + gatewayEntry.y) / 2);
    expect(BLACK_BOX.points.length).toBeGreaterThanOrEqual(4);
  });
  it("marks only internal tokens as hidden from the caller", () => {
    const internal = (Object.keys(TOKENS) as TokenKind[]).filter((kind) => TOKENS[kind].internal);
    expect(internal.sort()).toEqual(["identity", "key", "model", "record", "server"]);
  });
});

describe("cargoFor", () => {
  it("leaves APIM as the user token and arrives as the locked server token", () => {
    const start = cargoFor(CALL, 4, {}, 0);
    const end = cargoFor(CALL, 4, {}, 1); // swap phase: 0 before the flip, 1 after
    expect(start.map((c) => [c.label, c.locked])).toEqual([["user token", false]]);
    expect(end.map((c) => [c.label, c.locked])).toEqual([["server token", true]]);
  });
  it("carries every token of an ordinary step, and a plain label without tokens", () => {
    expect(cargoFor(CALL, 2, {}, 0.5).map((c) => c.label)).toEqual(["user token", "APIM identity proof"]);
    expect(cargoFor(CALL, 5, {}, 0.5).map((c) => c.label)).toEqual(["response"]);
    expect(cargoFor(CALL, 1, {}, 0.5)).toEqual([]);
  });
});

describe("callerSees", () => {
  it("shows only hops that start or end on the caller's side", () => {
    expect(callerSees(["frontend", "apim"])).toBe(true);
    expect(callerSees(["frontend", "entra"])).toBe(true);
    expect(callerSees(["apim", "entra"])).toBe(false);
    expect(callerSees(["gateway", "apim", "frontend"])).toBe(true);
    expect(callerSees(["gateway"])).toBe(false);
  });
});
