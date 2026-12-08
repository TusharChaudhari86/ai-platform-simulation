export type NodeId = "user" | "frontend" | "entra" | "apim" | "gateway" | "audit" | "keyvault" | "server" | "openai";
export type TokenKind = "code" | "id" | "user" | "app" | "forged" | "foreign" | "identity" | "server" | "model" | "key" | "record";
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

export interface EncodedToken {
  /** base64url, exactly as sent. */
  header: string;
  payload: string;
  /** The signature is never sent to the browser; only its length. */
  signature_chars: number;
}

export interface TokenView {
  label: string;
  claims: Record<string, unknown>;
  encoded?: EncodedToken;
}

export interface FlowResult {
  status: number;
  ok: boolean;
  message: string;
  ms: number;
  correlation_id: string | null;
  answer: string;
  /** mcp-gateway's x-gov-steps: what each governance step decided. */
  gov_steps: string | null;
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

// --- Audit tab ---------------------------------------------------------------------------

export type AuditSource = "gateway" | "apim" | "access" | "unknown";
/** Which record: capture (full request or answer), call (gateway verdicts), edge (APIM), access (group change), legacy (before the logging plan). */
export type AuditKind = "capture" | "call" | "edge" | "access" | "legacy" | "unknown";

/** One event in an audit hub: where it is stored, the fields the table shows, and the full body. */
export interface AuditEvent {
  hub: string;
  partition: string;
  sequence: number;
  enqueued_at: string;
  size: number;
  source: AuditSource;
  kind: AuditKind;
  correlation_id: string | null;
  phase: string | null;
  status: number | null;
  target: string | null;
  path: string | null;
  caller: string;
  client_app: string;
  summary: string;
  body: unknown;
  text: string | null;
  cut: boolean;
}

export interface AuditState {
  configured: boolean;
  namespace: string;
  hubs: string[];
  minutes: number;
  read_at: string;
  events: AuditEvent[];
  status: Record<string, "connecting" | "live" | "error">;
  errors: Record<string, string>;
  truncated: string[];
  message?: string;
}

// --- Usage tab ---------------------------------------------------------------------------

export type Row = Record<string, string | number | boolean | null>;

/** One section per query on the Aiplat*() functions; a failed section has an entry in errors instead. */
export interface UsageState {
  configured: boolean;
  workspace: string;
  environment: string;
  minutes: number;
  sections: Partial<Record<"tiles" | "tokens" | "tokens_by_model" | "auth_failures" | "denials" | "mcp_tools" | "recent" | "health" | "missing", Row[]>>;
  errors: Record<string, string>;
  message?: string;
}

export interface CallLogs {
  correlation: string;
  sections: Partial<Record<"edge" | "gateway" | "evidence", Row[]>>;
  errors: Record<string, string>;
}
