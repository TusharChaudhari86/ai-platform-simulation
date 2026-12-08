"""AI Platform sandbox UI: Access tab (RES access groups), Flow tab (sign-in and calls, animated),
Audit tab (what the audit hubs recorded) and Usage tab (tokens, sign-ins and access decisions
from Log Analytics, ai_platform logging plan).

    cd sandbox/ui && pnpm install && pnpm build
    cd sandbox && .venv/bin/uvicorn server:app --port 8500

Runs on localhost only, with your Azure CLI login for the Access tab (you must own the groups) and the
Audit tab (Event Hubs Data Receiver, your IP in operator_ips) and the Usage tab (Log Analytics Reader on
the zone workspace).
"""

import importlib.util
import os
from pathlib import Path

from azure.identity.aio import AzureCliCredential

import access_api
import audit_api
import flow_api
import logs_api
import poc
from web import create_app

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("grant_access", HERE.parent / "ai-platform/infra/stacks/env/identity/grant_access.py")
ga = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ga)

ENV = os.environ.get("AIPLAT_ENV", "dev")
GROUPS = ga.load_groups(ENV)  # from the identity stack's res_groups output
# Where a guest lands after accepting the invitation.
INVITE_REDIRECT = os.environ.get("INVITE_REDIRECT_URL", "https://myapps.microsoft.com")
UI_REDIRECT_URI = os.environ.get("UI_REDIRECT_URI", "http://localhost:8500/auth/callback")
# The audit hubs (ai_platform data stack); the Audit tab says what to set when these are missing.
AUDIT_NAMESPACE = os.environ.get("AUDIT_EVENTHUB_NAMESPACE", "")
AUDIT_HUBS = [hub.strip() for hub in os.environ.get("AUDIT_HUBS", "").split(",") if hub.strip()]
# The zone's Log Analytics workspace ID (a GUID); the Usage tab says what to set when it is missing.
LOG_ANALYTICS_WORKSPACE_ID = os.environ.get("LOG_ANALYTICS_WORKSPACE_ID", "")

app = create_app(
    [
        access_api.make_router(access_api.AccessService(ga, GROUPS, ENV, INVITE_REDIRECT)),
        flow_api.make_router(poc, {g["object_id"]: g["display_name"] for g in GROUPS.values()}, UI_REDIRECT_URI),
        audit_api.make_router(
            audit_api.EventHubFeed(AUDIT_NAMESPACE, AUDIT_HUBS, AzureCliCredential()) if AUDIT_NAMESPACE and AUDIT_HUBS else None,
            AUDIT_NAMESPACE,
            AUDIT_HUBS,
        ),
        logs_api.make_router(
            logs_api.make_runner(LOG_ANALYTICS_WORKSPACE_ID, AzureCliCredential()) if LOG_ANALYTICS_WORKSPACE_ID else None,
            LOG_ANALYTICS_WORKSPACE_ID,
            ENV,
        ),
    ],
    HERE / "ui" / "dist",
)
