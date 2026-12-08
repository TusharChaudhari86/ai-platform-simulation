import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "@/App";
import "@/styles/tokens.css";
import "@/styles/app.css";
import "@/styles/flow.css";
import "@/styles/audit.css";
import "@/styles/usage.css";

document.documentElement.dataset.theme = localStorage.getItem("theme") ?? "dark";
const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
