"""AI Platform sandbox UI: Access tab (RES access groups) and Flow tab (sign-in and calls, animated).

    cd sandbox/ui && pnpm install && pnpm build
    cd sandbox && .venv/bin/uvicorn server:app --port 8500

Runs on localhost only, with your Azure CLI login for the Access tab (you must own the groups).
"""

import importlib.util
import os
from pathlib import Path

import access_api
import flow_api
import poc
from web import create_app

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("grant_access", HERE.parent / "ai_platform/infra/stacks/env/identity/grant_access.py")
ga = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ga)

ENV = os.environ.get("AIPLAT_ENV", "dev")
GROUPS = ga.load_groups(ENV)  # from the identity stack's res_groups output
# Where a guest lands after accepting the invitation.
INVITE_REDIRECT = os.environ.get("INVITE_REDIRECT_URL", "https://myapps.microsoft.com")
UI_REDIRECT_URI = os.environ.get("UI_REDIRECT_URI", "http://localhost:8500/auth/callback")

app = create_app(
    [
        access_api.make_router(access_api.AccessService(ga, GROUPS, ENV, INVITE_REDIRECT)),
        flow_api.make_router(poc, {g["object_id"]: g["display_name"] for g in GROUPS.values()}, UI_REDIRECT_URI),
    ],
    HERE / "ui" / "dist",
)
