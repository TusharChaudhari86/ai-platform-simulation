import type { Session } from "@/types";

interface Props {
  session: Session;
  active: string | null;
  busy: boolean;
  onRun: (scenario: string) => void;
  onSignOut: () => void;
}

export function ScenarioBar({ session, active, busy, onRun, onSignOut }: Props) {
  const expired = session.expires_at !== undefined && session.expires_at * 1000 < Date.now();
  return (
    <div className="toolbar">
      <div className="scenarios">
        {session.scenarios.map((scenario) => (
          <button
            key={scenario.id}
            className={scenario.id === active ? "scenario on" : "scenario"}
            disabled={busy || (scenario.needs_user && !session.signed_in)}
            title={scenario.needs_user && !session.signed_in ? "Sign in first" : undefined}
            onClick={() => onRun(scenario.id)}
          >
            {scenario.title}
          </button>
        ))}
      </div>
      <span className="spacer" />
      {session.signed_in ? (
        <div className="who-signed">
          <span className={expired ? "warn-text" : "muted"}>
            {session.name || session.username}
            {expired ? " · token expired, sign in again" : session.expires_at ? ` · token until ${new Date(session.expires_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}
          </span>
          <a className="button" href="/auth/login" title="Get a fresh token; picks up access changes">New token</a>
          <button className="ghost" onClick={onSignOut}>Sign out</button>
        </div>
      ) : (
        <a className="button primary" href="/auth/login">Sign in with Microsoft</a>
      )}
    </div>
  );
}
