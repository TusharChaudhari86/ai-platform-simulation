import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "@/app/App";
import "@/styles/tokens.css";
import "@/styles/app.css";
import "@/features/flow/flow.css";
import "@/features/audit/audit.css";
import "@/features/usage/usage.css";

document.documentElement.dataset.theme = localStorage.getItem("theme") ?? "dark";
const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
