import { useState } from "react";
import { AccessTab } from "@/access/AccessTab";
import { AuditTab } from "@/audit/AuditTab";
import { FlowTab } from "@/flow/FlowTab";
import { UsageTab } from "@/usage/UsageTab";

type Tab = "access" | "flow" | "audit" | "usage";
const TABS: [Tab, string][] = [
  ["access", "Access"],
  ["flow", "Flow"],
  ["audit", "Audit"],
  ["usage", "Usage"],
];
const CRUMBS: Record<Tab, string> = {
  access: "Who may use what",
  flow: "Sign-in, tokens and calls, step by step",
  audit: "What the audit hubs recorded",
  usage: "Tokens, sign-ins and access decisions, from Log Analytics",
};

const initialTab = (): Tab => {
  const asked = new URLSearchParams(window.location.search).get("tab");
  return TABS.some(([id]) => id === asked) ? (asked as Tab) : "access";
};

export function App() {
  const [tab, setTab] = useState<Tab>(initialTab);
  const [auditFilter, setAuditFilter] = useState(() => new URLSearchParams(window.location.search).get("correlation") ?? "");
  const [theme, setTheme] = useState(document.documentElement.dataset.theme ?? "dark");

  const pick = (next: Tab) => {
    window.history.replaceState(null, "", `/?tab=${next}`);
    setTab(next);
  };
  const [usageCall, setUsageCall] = useState(() => new URLSearchParams(window.location.search).get("call") ?? "");
  const openUsage = (correlation: string) => {
    setUsageCall(correlation);
    pick("usage");
  };
  const openAudit = (correlation: string) => {
    setAuditFilter(correlation);
    pick("audit");
  };
  const switchTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    setTheme(next);
  };

  return (
    <div id="app">
      <header>
        <div className="brand">
          <span className="logo" aria-hidden="true" />
          AI Platform <span>Sandbox</span>
        </div>
        <nav className="mode-switch" aria-label="Views">
          {TABS.map(([id, label]) => (
            <button key={id} className={id === tab ? "active" : ""} aria-current={id === tab ? "page" : undefined} onClick={() => pick(id)}>
              {label}
            </button>
          ))}
        </nav>
        <span className="crumbs">{CRUMBS[tab]}</span>
        <span className="spacer" />
        <button className="ghost" onClick={switchTheme} title="Switch light / dark theme" aria-label="Switch theme">
          {theme === "dark" ? "☀" : "☾"}
        </button>
      </header>
      {tab === "access" && <AccessTab />}
      {tab === "flow" && <FlowTab onAudit={openAudit} />}
      {tab === "audit" && <AuditTab key={auditFilter} initialText={auditFilter} onUsage={openUsage} />}
      {tab === "usage" && <UsageTab key={usageCall} initialCorrelation={usageCall} onAudit={openAudit} />}
    </div>
  );
}
