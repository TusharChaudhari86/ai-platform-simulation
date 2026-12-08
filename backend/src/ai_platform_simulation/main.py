"""AI Platform simulation: Access tab (RES access groups), Flow tab (sign-in and calls, animated),
Audit tab (what the audit hubs recorded) and Usage tab (tokens, sign-ins and access decisions
from Log Analytics, ai-platform logging plan).

    make install && make build
    make run          # uvicorn ai_platform_simulation.main:app --port 8500

Runs on localhost only, with your Azure CLI login for the Access tab (you must own the groups) and the
Audit tab (Event Hubs Data Receiver, your IP in operator_ips) and the Usage tab (Log Analytics Reader on
the zone workspace).
"""

from azure.identity.aio import AzureCliCredential

from ai_platform_simulation.api import access, audit, flow, usage
from ai_platform_simulation.app import create_app
from ai_platform_simulation.clients import entra
from ai_platform_simulation.config import load_grant_access, load_settings

settings = load_settings()
ga = load_grant_access(settings.infra_dir)
GROUPS = ga.load_groups(settings.env)  # from the identity stack's res_groups output

audit_feed = (
    audit.EventHubFeed(settings.audit_namespace, settings.audit_hubs, AzureCliCredential())
    if settings.audit_namespace and settings.audit_hubs
    else None
)
usage_runner = (
    usage.make_runner(settings.log_analytics_workspace_id, AzureCliCredential())
    if settings.log_analytics_workspace_id
    else None
)

app = create_app(
    [
        access.make_router(access.AccessService(ga, GROUPS, settings.env, settings.invite_redirect)),
        flow.make_router(entra, {g["object_id"]: g["display_name"] for g in GROUPS.values()}, settings.ui_redirect_uri),
        audit.make_router(audit_feed, settings.audit_namespace, settings.audit_hubs),
        usage.make_router(usage_runner, settings.log_analytics_workspace_id, settings.env),
    ],
    settings.ui_dist_dir,
)
