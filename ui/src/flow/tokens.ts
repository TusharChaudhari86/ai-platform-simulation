import type { EncodedToken, TokenKind, TokenView } from "@/types";

export interface TokenMeta {
  label: string;
  /** CSS colour variable for this kind of token. */
  color: string;
  what: string;
  /** Where its value lives, when the frontend never holds it. */
  hiddenIn?: string;
  /** Lives only inside the black box: the user or app never sees or holds it. */
  internal?: boolean;
}

export const TOKENS: Record<TokenKind, TokenMeta> = {
  code: { label: "one-time code", color: "var(--t-code)", what: "Not a token. Proves the user just signed in; the frontend trades it, with its secret, for tokens.", hiddenIn: "the browser redirect; the frontend trades it at once and keeps nothing" },
  id: { label: "ID token", color: "var(--t-id)", what: "Tells the frontend who signed in. Never sent to APIM." },
  user: { label: "user token", color: "var(--t-user)", what: "For the platform API, on behalf of the user. Ends at APIM." },
  app: { label: "app token", color: "var(--t-app)", what: "For the platform API, as the frontend itself. No user. Ends at APIM." },
  forged: { label: "forged token", color: "var(--danger)", what: "Looks like a token, signed by nobody. Fails the signature check." },
  foreign: { label: "other API's token", color: "var(--t-foreign)", what: "Real, but issued for another API. Fails the audience check." },
  identity: { label: "APIM identity proof", color: "var(--t-code)", what: "APIM's managed identity proves it is APIM. Replaces a client secret; cannot be seen from outside.", hiddenIn: "APIM and the gateway (managed identities)", internal: true },
  server: { label: "server token", color: "var(--t-server)", what: "For mcp-gateway only. APIM got it by swapping the front token.", hiddenIn: "APIM, which gets it from Entra and sends it only to mcp-gateway", internal: true },
  model: { label: "model token", color: "var(--t-model)", what: "For Azure OpenAI, about the gateway itself (its workload identity). Cannot be seen from outside.", hiddenIn: "mcp-gateway, which gets it with its workload identity", internal: true },
  key: { label: "server key", color: "var(--t-key)", what: "platform-tools' own key, read from Key Vault by the gateway. The only credential that reaches the MCP server.", hiddenIn: "Key Vault and mcp-gateway", internal: true },
  record: { label: "audit record", color: "var(--t-record)", what: "The full request or response, written to Event Hubs before anything else happens (or the call is refused).", hiddenIn: "Event Hubs", internal: true },
};

/** Claims in display order, with what each means in plain words. */
export const CLAIMS: [string, string][] = [
  ["aud", "who the token is for"],
  ["azp", "app that asked for it"],
  ["oid", "who it is about"],
  ["sub", "subject (for APIM's proof: its identity)"],
  ["scp", "what the app may do for the user"],
  ["roles", "what the caller itself may do"],
  ["groups", "access groups (RES)"],
  ["exp", "expires at"],
  ["name", "name"],
  ["preferred_username", "sign-in name"],
  ["chars", "length (the key itself is never shown)"],
  ["sha256", "fingerprint (SHA-256, first 12)"],
  ["from", "read from"],
  ["records", "written"],
  ["exchange", "token exchange"],
];

export function claimText(claim: string, value: unknown): string {
  if (claim === "exp" && typeof value === "number") return new Date(value * 1000).toLocaleTimeString();
  return Array.isArray(value) ? value.join(", ") : String(value);
}

/** Short form for a moving chip: the start of the header and the end of the payload. */
export function shortValue(encoded: EncodedToken | undefined): string {
  if (!encoded) return "";
  return `${encoded.header.slice(0, 8)}…${encoded.payload.slice(-6)}.•••`;
}

/** What a moving chip shows as its value: the token as sent, or a safe summary of a secret or a record. */
export function chipValue(view: TokenView | undefined): string {
  if (!view) return "";
  if (view.encoded) return shortValue(view.encoded);
  const c = view.claims;
  if (typeof c.sha256 === "string") return `secret, sha256:${c.sha256}`;
  if (Array.isArray(c.records)) return `${c.records.length} record(s) to Event Hubs`;
  if (typeof c.exchange === "string") return "cached: no new exchange";
  return "";
}
