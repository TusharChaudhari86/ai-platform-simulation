import type { TokenKind } from "@/types";

export interface TokenMeta {
  label: string;
  /** CSS colour variable for this kind of token. */
  color: string;
  what: string;
}

export const TOKENS: Record<TokenKind, TokenMeta> = {
  code: { label: "one-time code", color: "var(--t-code)", what: "Not a token. Proves the user just signed in; the frontend trades it, with its secret, for tokens." },
  id: { label: "ID token", color: "var(--t-id)", what: "Tells the frontend who signed in. Never sent to APIM." },
  user: { label: "user token", color: "var(--t-user)", what: "For the platform API, on behalf of the user. Ends at APIM." },
  app: { label: "app token", color: "var(--t-app)", what: "For the platform API, as the frontend itself. No user. Ends at APIM." },
  forged: { label: "forged token", color: "var(--danger)", what: "Looks like a token, signed by nobody. Fails the signature check." },
  foreign: { label: "other API's token", color: "var(--t-foreign)", what: "Real, but issued for another API. Fails the audience check." },
  identity: { label: "APIM identity proof", color: "var(--t-code)", what: "APIM's managed identity proves it is APIM. Replaces a client secret; cannot be seen from outside." },
  server: { label: "server token", color: "var(--t-server)", what: "For mcp-gateway only. APIM got it by swapping the front token." },
  model: { label: "model token", color: "var(--t-model)", what: "For Azure OpenAI, about APIM itself. Cannot be seen from outside." },
};

/** Claims in display order, with what each means in plain words. */
export const CLAIMS: [string, string][] = [
  ["aud", "who the token is for"],
  ["azp", "app that asked for it"],
  ["oid", "who it is about"],
  ["scp", "what the app may do for the user"],
  ["roles", "what the caller itself may do"],
  ["groups", "access groups (RES)"],
  ["exp", "expires at"],
  ["name", "name"],
  ["preferred_username", "sign-in name"],
];

export function claimText(claim: string, value: unknown): string {
  if (claim === "exp" && typeof value === "number") return new Date(value * 1000).toLocaleTimeString();
  return Array.isArray(value) ? value.join(", ") : String(value);
}
