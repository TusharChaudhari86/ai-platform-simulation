# AI Platform Simulation

A local web app for walking through the AI platform built by [ai-platform](https://github.com/TusharChaudhari86/ai-platform):

- **Access**: manage who is in the RES access groups.
- **Flow**: sign in through Entra ID, make real calls through APIM, and watch each step and token on an animated network diagram.
- **Audit**: events recorded in the audit Event Hubs.
- **Usage**: tokens, sign-ins and access decisions from Log Analytics.

It runs on localhost only and uses your Azure CLI login.

## Layout

```
ai-platform-simulation/
├── backend/                         FastAPI server (Python 3.11+)
│   ├── pyproject.toml               dependencies, pytest and ruff config
│   ├── .env.example                 settings to copy into backend/.env
│   ├── src/ai_platform_simulation/
│   │   ├── main.py                  ASGI entry point: wires settings, clients and routers
│   │   ├── app.py                   app factory: local-only guards, serves the built UI
│   │   ├── config.py                settings from the environment and backend/.env
│   │   ├── api/                     one router per tab: access, flow, audit, usage
│   │   ├── services/                domain logic (flow_steps: a call as animated steps)
│   │   └── clients/                 external systems (entra: MSAL sign-in, APIM calls)
│   ├── tests/                       pytest, mirrors src/ (api/, services/)
│   └── notebooks/                   entra_apim_poc.ipynb, an end-to-end walkthrough
├── frontend/                        React 19 + TypeScript + Vite
│   └── src/
│       ├── main.tsx                 entry point
│       ├── app/                     app shell and tab switching
│       ├── features/<tab>/          access, audit, flow, usage
│       │   ├── index.ts             the feature's public entry point
│       │   ├── components/          React components
│       │   ├── lib/                 pure logic, with colocated *.test.ts
│       │   └── hooks/               React hooks (flow)
│       ├── lib/                     shared helpers (api client)
│       ├── types/                   API response types
│       └── styles/                  global design tokens and base styles
└── Makefile                         install, build, run, test
```

Imports use the `@/` alias for `frontend/src`. Features import each other only through `features/<tab>/index.ts`.

## Prerequisites

- Python 3.11+, Node 20+ and pnpm
- Azure CLI, signed in (`az login`)
- [ai-platform](https://github.com/TusharChaudhari86/ai-platform) checked out next to this repo (the Access tab loads `infra/stacks/env/identity/grant_access.py` from it), or `AIPLAT_INFRA_DIR` set

## Setup and run

```bash
cp backend/.env.example backend/.env   # then fill in the values
make install
make build                             # builds frontend/dist, which the server serves
make run                               # http://localhost:8500
```

For frontend work, run `make run` and `make dev-frontend` together; Vite proxies `/api` and `/auth` to port 8500. Sign-in returns to 8500, so use the built UI to sign in.

Azure rights per tab: own the groups (Access), Event Hubs Data Receiver and your IP in `operator_ips` (Audit), Log Analytics Reader on the zone workspace (Usage).

## Tests

```bash
make test        # pytest with coverage, then vitest
make lint        # ruff
make typecheck   # tsc
```
