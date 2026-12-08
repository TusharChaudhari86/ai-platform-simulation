import { describe, expect, it } from "vitest";
import { appLabel, formatNumber, parseDynamic, requestOutcome, requestTone, tileTone, toBars, userLabel } from "@/features/usage/lib/format";

describe("formatNumber", () => {
  it("groups, abbreviates and leaves blanks blank", () => {
    expect(formatNumber(1234)).toBe((1234).toLocaleString());
    expect(formatNumber(2_500_000)).toBe("2.5M");
    expect(formatNumber(250_000)).toBe("250k");
    expect(formatNumber(null)).toBe("");
    expect(formatNumber("n/a")).toBe("n/a");
  });
});

describe("toBars", () => {
  it("scales to the largest, drops zeros, keeps the top ones", () => {
    const bars = toBars([{ Label: "a", Count: 5 }, { Label: "b", Count: 10 }, { Label: "c", Count: 0 }], "Label", "Count");
    expect(bars.map((b) => [b.label, b.share])).toEqual([["b", 1], ["a", 0.5]]);
    expect(toBars(undefined, "Label", "Count")).toEqual([]);
    expect(toBars([{ Label: "", Count: 1 }], "Label", "Count")[0]?.label).toBe("(none)");
  });
});

describe("requests", () => {
  it("names why a request failed", () => {
    expect(requestTone({ AuthOutcome: "failure" })).toBe("bad");
    expect(requestOutcome({ AuthOutcome: "failure", AuthFailureReason: "TokenNotPresent" })).toBe("sign-in: TokenNotPresent");
    expect(requestOutcome({ AuthOutcome: "success", AuthzDecision: "deny", AuthzRule: "token-limit" })).toBe("denied: token-limit");
    expect(requestTone({ AuthOutcome: "success", AuthzDecision: "allow", GatewayOutcome: "deny", Status: 403 })).toBe("bad");
    expect(requestTone({ AuthOutcome: "success", AuthzDecision: "allow", Status: 502 })).toBe("warn");
    expect(requestOutcome({ AuthOutcome: "success", AuthzDecision: "allow", AuthzRule: "app-role" })).toBe("allowed: app-role");
  });

  it("flags problem tiles only when above zero", () => {
    expect(tileTone("Errors", 2)).toBe("warn");
    expect(tileTone("Errors", 0)).toBe("neutral");
    expect(tileTone("Tokens", 900)).toBe("neutral");
  });

  it("parses dynamic columns sent as JSON text", () => {
    expect(parseDynamic('{"secret":1}')).toEqual({ secret: 1 });
    expect(parseDynamic("")).toEqual({});
    expect(parseDynamic("{oops")).toEqual({});
  });
});

describe("who", () => {
  it("says when nobody signed in", () => {
    expect(appLabel({ App: "" })).toBe("(not signed in)");
    expect(userLabel({ App: "", User: "" })).toBe("");
    expect(userLabel({ App: "sample-app", User: "" })).toBe("app only");
    expect(userLabel({ App: "x", User: "a@b.example" })).toBe("a@b.example");
  });
});
