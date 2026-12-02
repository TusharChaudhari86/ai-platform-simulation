import { useState } from "react";
import { AccessTab } from "@/access/AccessTab";
import { FlowTab } from "@/flow/FlowTab";

type Tab = "access" | "flow";
const TABS: [Tab, string][] = [
  ["access", "Access"],
  ["flow", "Flow"],
];

const initialTab = (): Tab => (new URLSearchParams(window.location.search).get("tab") === "flow" ? "flow" : "access");

export function App() {
  const [tab, setTab] = useState<Tab>(initialTab);
  const [theme, setTheme] = useState(document.documentElement.dataset.theme ?? "dark");

  const pick = (next: Tab) => {
    window.history.replaceState(null, "", `/?tab=${next}`);
    setTab(next);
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
        <span className="crumbs">{tab === "access" ? "Who may use what" : "Sign-in, tokens and calls, step by step"}</span>
        <span className="spacer" />
        <button className="ghost" onClick={switchTheme} title="Switch light / dark theme" aria-label="Switch theme">
          {theme === "dark" ? "☀" : "☾"}
        </button>
      </header>
      {tab === "access" ? <AccessTab /> : <FlowTab />}
    </div>
  );
}
