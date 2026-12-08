import { useEffect, useState } from "react";
import { type Action, GrantPanel } from "@/features/access/components/GrantPanel";
import { UsersTable } from "@/features/access/components/UsersTable";
import { get, post } from "@/lib/api";
import type { AccessState } from "@/types";

/** RES access groups: who has what, and grant, revoke or invite. */
export function AccessTab() {
  const [state, setState] = useState<AccessState | null>(null);
  const [email, setEmail] = useState("");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    get<AccessState>("/api/access").then(setState).catch((problem: Error) => setError(problem.message));
  }, []);

  const submit = async (action: Action, keys: string[]) => {
    setBusy(true);
    setError("");
    try {
      setState(await post<AccessState>("/api/access", { user: email, action, keys }));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    } finally {
      setBusy(false);
    }
  };

  if (!state) return <div className="empty-state">{error || "Loading access groups…"}</div>;
  const query = filter.toLowerCase();
  const shown = state.users.filter((user) => `${user.name} ${user.email}`.toLowerCase().includes(query));
  return (
    <div className="access">
      <main>
        <div className="toolbar">
          <h2>Users</h2>
          <span className="count">{state.users.length}</span>
          <span className="crumb faint">{state.env} · access groups (RES)</span>
          <span className="spacer" />
          <input type="search" placeholder="Filter users…" aria-label="Filter users" value={filter} onChange={(event) => setFilter(event.target.value)} />
        </div>
        <UsersTable columns={state.columns} users={shown} selected={email} onPick={setEmail} />
      </main>
      <GrantPanel
        columns={state.columns}
        email={email}
        busy={busy}
        messages={error ? [{ kind: "err", text: error }] : state.messages}
        onEmail={setEmail}
        onSubmit={submit}
      />
    </div>
  );
}
