export type NodeId = "user" | "frontend" | "entra" | "apim" | "gateway" | "server" | "openai";
export type TokenKind = "code" | "id" | "user" | "app" | "forged" | "foreign" | "identity" | "server" | "model";
export type Outcome = "ok" | "fail" | "skip";

export interface Step {
  id: string;
  title: string;
  detail: string;
  /** One node: a check inside it. More: travel along these nodes. */
  path: NodeId[];
  tokens: TokenKind[];
  outcome: Outcome;
  /** False when the client cannot see this step and it is inferred from the final response. */
  observed: boolean;
}

export interface TokenView {
  label: string;
  claims: Record<string, unknown>;
}

export interface FlowResult {
  status: number;
  ok: boolean;
  message: string;
  ms: number;
  correlation_id: string | null;
  answer: string;
  sent_headers: Record<string, string> | null;
}

export interface Flow {
  scenario: string;
  title: string;
  steps: Step[];
  tokens: Partial<Record<TokenKind, TokenView>>;
  result: FlowResult | null;
}

export interface Scenario {
  id: string;
  title: string;
  needs_user: boolean;
}

export interface Session {
  signed_in: boolean;
  scenarios: Scenario[];
  /** Why the last sign-in was refused; empty when it was not. */
  auth_error: string;
  name?: string;
  username?: string;
  expires_at?: number;
}

export interface Column {
  key: string;
  display_name: string;
  grants: string;
  sign_in: boolean;
}

export interface AccessUser {
  id: string;
  name: string;
  email: string;
  keys: string[];
}

export interface Message {
  kind: "ok" | "warn" | "err";
  text: string;
}

export interface AccessState {
  env: string;
  columns: Column[];
  users: AccessUser[];
  messages: Message[];
}
