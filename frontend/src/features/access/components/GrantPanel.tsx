import { useState } from "react";
import type { Column, Message } from "@/types";

export type Action = "grant" | "revoke" | "revoke_all" | "invite";

interface Props {
  columns: Column[];
  email: string;
  busy: boolean;
  messages: Message[];
  onEmail: (email: string) => void;
  onSubmit: (action: Action, keys: string[]) => void;
}

const CONFIRM: Partial<Record<Action, (email: string) => string>> = {
  revoke_all: (email) => `Revoke all platform access (${email})?\n\nRemoves them from every access group. Their account stays in the tenant.`,
  invite: (email) => `Send a Microsoft invitation email to ${email}?`,
};

export function GrantPanel({ columns, email, busy, messages, onEmail, onSubmit }: Props) {
  const [picked, setPicked] = useState<string[]>([]);
  const toggle = (key: string) => setPicked((current) => (current.includes(key) ? current.filter((k) => k !== key) : [...current, key]));

  const submit = (action: Action, form: HTMLFormElement | null) => {
    if (!form?.reportValidity()) return;
    const question = CONFIRM[action]?.(email);
    if (question && !window.confirm(question)) return;
    onSubmit(action, picked);
  };

  return (
    <aside>
      <h3>Grant or revoke</h3>
      <div className="muted small-text">Pick a user in the table or type an email.</div>
      <form onSubmit={(event) => event.preventDefault()}>
        <div className="label">User</div>
        <input type="email" placeholder="name@company.com" value={email} required onChange={(event) => onEmail(event.target.value)} />
        <div className="label">Access</div>
        {columns.map((column) => (
          <label key={column.key} className={column.sign_in ? "opt locked" : "opt"}>
            <input type="checkbox" disabled={column.sign_in} checked={column.sign_in || picked.includes(column.key)} onChange={() => toggle(column.key)} />
            <span>
              {column.key}
              {column.sign_in && " · sign-in, always included"}
              <small>{column.display_name} → {column.grants}</small>
            </span>
          </label>
        ))}
        <div className="actions">
          <button type="button" className="primary" disabled={busy} onClick={(event) => submit("grant", event.currentTarget.form)}>Grant</button>
          <button type="button" disabled={busy} onClick={(event) => submit("revoke", event.currentTarget.form)}>Revoke</button>
          <button type="button" className="danger" disabled={busy} title="Remove from every access group; the account stays in the tenant" onClick={(event) => submit("revoke_all", event.currentTarget.form)}>
            Revoke all
          </button>
        </div>
        <div className="invite">
          <span className="muted">Not in the tenant yet?</span>
          <button type="button" disabled={busy} onClick={(event) => submit("invite", event.currentTarget.form)}>Invite guest</button>
        </div>
      </form>
      <div className="result">
        {busy && <div className="msg warn">Applying and waiting for Entra to confirm (about 10 s)…</div>}
        {!busy && messages.map((message, i) => <div key={i} className={`msg ${message.kind}`}>{message.text}</div>)}
      </div>
      <div className="note">
        Users reach models and MCP only through the SSO frontend, so sign-in comes with every grant. Revoke all removes every access group but never the
        account itself. Changes apply on the user's next token (up to 1 hour); the Flow tab shows this.
      </div>
    </aside>
  );
}
