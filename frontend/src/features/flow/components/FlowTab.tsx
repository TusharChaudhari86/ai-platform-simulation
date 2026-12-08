import { useCallback, useEffect, useState } from "react";
import { get, post } from "@/lib/api";
import { Legend } from "@/features/flow/components/Legend";
import { type DiagramView, NetworkDiagram } from "@/features/flow/components/NetworkDiagram";
import { PlayerBar } from "@/features/flow/components/PlayerBar";
import { ResultBar } from "@/features/flow/components/ResultBar";
import { ScenarioBar } from "@/features/flow/components/ScenarioBar";
import { StepList } from "@/features/flow/components/StepList";
import { StepPanel } from "@/features/flow/components/StepPanel";
import { TokenCard } from "@/features/flow/components/TokenCard";
import { usePlayer } from "@/features/flow/hooks/usePlayer";
import type { Flow, Session, Step, TokenKind } from "@/types";

const NO_STEPS: Step[] = [];
const VIEWS: [DiagramView, string, string][] = [
  ["platform", "Platform view", "Everything, as the platform team sees it"],
  ["caller", "Caller's view", "Only what a user or app can see from outside: the rest is a black box"],
];
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Sign-in and calls through the platform, played back step by step on the network. */
export function FlowTab({ onAudit }: { onAudit?: (correlation: string) => void }) {
  const [session, setSession] = useState<Session | null>(null);
  const [flow, setFlow] = useState<Flow | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [view, setView] = useState<DiagramView>("platform");
  const steps = flow?.steps ?? NO_STEPS;
  const player = usePlayer(steps, speed);
  const step = steps[player.state.index];
  const finished = player.state.index >= steps.length - 1 && player.state.progress >= 1;

  const run = useCallback(async (scenario: string) => {
    setBusy(true);
    setError("");
    try {
      setFlow(await post<Flow>("/api/flow/run", { scenario }));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    // The URL carries only a one-time ID; the server hands out the reason once, so no link can put text here.
    const failure = params.get("auth_error");
    const justSignedIn = params.has("signed_in");
    window.history.replaceState(null, "", "/?tab=flow");
    get<Session>(failure ? `/api/session?auth_error=${encodeURIComponent(failure)}` : "/api/session")
      .then((loaded) => {
        setSession(loaded);
        if (loaded.auth_error) setError(`Sign-in refused: ${loaded.auth_error}`);
        if (justSignedIn && loaded.signed_in) void run("sign_in");
      })
      .catch((problem: Error) => setError(problem.message));
  }, [run]);

  const signOut = async () => {
    try {
      await post("/auth/logout");
      setFlow(null);
      setSession(await get<Session>("/api/session"));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    }
  };

  if (!session) return <div className="empty-state">{error || "Loading…"}</div>;
  return (
    <div className="flow">
      <main>
        <ScenarioBar session={session} active={flow?.scenario ?? null} busy={busy} onRun={run} onSignOut={signOut} />
        {error && <div className="msg err banner">{error}</div>}
        <div className="canvas">
          <NetworkDiagram steps={steps} player={player.state} reducedMotion={reducedMotion} tokens={flow?.tokens ?? {}} view={view} />
          <div className="mode-switch view-switch" role="group" aria-label="Whose view">
            {VIEWS.map(([id, label, hint]) => (
              <button key={id} className={id === view ? "active" : ""} aria-pressed={id === view} title={hint} onClick={() => setView(id)}>
                {label}
              </button>
            ))}
          </div>
          <Legend steps={steps} />
          {!flow && (
            <div className="hint-card">
              {session.signed_in ? "Pick a scenario above to watch it travel." : "Sign in with Microsoft, then pick a scenario. The bad-token scenarios work without signing in."}
            </div>
          )}
        </div>
        {flow && <PlayerBar player={player} total={steps.length} speed={speed} onSpeed={setSpeed} />}
        {flow?.result && finished && <ResultBar result={flow.result} onAudit={onAudit} />}
      </main>
      <aside>
        {flow && step ? (
          <>
            <div className="label">{flow.title}</div>
            <StepPanel flow={flow} step={step} index={player.state.index} />
            <StepList steps={steps} current={player.state.index} onPick={player.goTo} />
            <details className="all-tokens">
              <summary>Tokens seen in this run</summary>
              {(Object.keys(flow.tokens) as TokenKind[]).map((kind) => (
                <TokenCard key={kind} kind={kind} view={flow.tokens[kind]} swappedFrom={kind === "server" ? (flow.tokens.user ?? flow.tokens.app) : undefined} />
              ))}
            </details>
          </>
        ) : (
          <div className="muted intro">
            <h3>How to read this</h3>
            <p>Each scenario makes a <b>real call</b> against DEV, then replays it on the network.</p>
            <p>Coloured chips are tokens. Watch where each one stops: the user token ends at APIM. At the <b>token swap</b> it turns into a server token (traded at Entra), which goes on to mcp-gateway; only the gateway's own key or identity reaches the MCP server or the model.</p>
            <p>The hatched area is a <b>black box</b> to the user or app: internal tokens (🔒), credentials, policies and endpoints. Switch to <b>Caller's view</b> to see only what an outside caller sees.</p>
            <p>mcp-gateway runs four steps on every call: <b>capture</b> to Event Hubs and its kill switch, <b>server access</b>, <b>policy</b> on the request and the answer, and <b>credentials</b> from Key Vault.</p>
            <p><span className="tag observed">observed</span> steps were seen in the real response, including the gateway's x-gov-steps header. <span className="tag inferred">inferred</span> steps are worked out from it.</p>
            <p>Raw tokens never leave the local server; only their claims are shown here.</p>
          </div>
        )}
      </aside>
    </div>
  );
}
