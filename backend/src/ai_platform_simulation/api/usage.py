"""Usage tab API: what Log Analytics holds about the platform's use (ai_platform logging plan).

Reads only the `Aiplat*()` KQL functions in the zone workspace (the same contract the
workbook uses): requests, token usage, authentication, authorization, MCP tools, evidence
and the log pipeline's health. Rows arrive a few minutes after a call (ingestion delay).

Reads with your Azure CLI sign-in (Log Analytics Reader on the workspace or more).
Never reads evidence content: only its blob names, hashes and completeness.
"""

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Any, Protocol

from fastapi import APIRouter, HTTPException

log = logging.getLogger(__name__)

WINDOWS = (60, 360, 1440, 10080)  # minutes: 1 hour, 6 hours, 1 day, 7 days
CACHE_SECONDS = 20
CORRELATION = re.compile(r"^[A-Za-z0-9-]{8,64}$")
ENVIRONMENT = re.compile(r"^[a-z][a-z0-9]{1,15}$")
APP = "iff(isnotempty(AppName), AppName, AppId)"
USER = "iff(isnotempty(UserUpn), UserUpn, UserOid)"


class Runner(Protocol):
    async def __call__(self, query: str, minutes: int) -> list[dict[str, Any]]: ...


def overview_queries(env: str) -> dict[str, str]:
    """One KQL query per section of the tab, all on the Aiplat*() functions, filtered to one environment."""
    where = f"| where Environment == '{env}'"
    return {
        "tiles": f"""let r = AiplatRequests() {where};
let e = AiplatEvidence() {where};
union
  (r | summarize Value = todouble(count()) | extend Metric = 'Requests', Order = 0),
  (r | summarize Value = todouble(countif(Status >= 400)) | extend Metric = 'Errors', Order = 1),
  (r | summarize Value = todouble(countif(AuthOutcome == 'failure')) | extend Metric = 'Sign-in failures', Order = 2),
  (r | summarize Value = todouble(countif(AuthzDecision == 'deny')) | extend Metric = 'Denied at APIM', Order = 3),
  (r | summarize Value = todouble(sum(TotalTokens)) | extend Metric = 'Tokens', Order = 4),
  (r | summarize Value = todouble(dcountif(AppId, isnotempty(AppId))) | extend Metric = 'Apps', Order = 5),
  (r | summarize Value = todouble(dcountif(UserOid, isnotempty(UserOid))) | extend Metric = 'Users', Order = 6),
  (e | summarize Value = todouble(countif(not(Complete))) | extend Metric = 'Calls without full evidence', Order = 7)
| order by Order asc | project Metric, Value""",
        "tokens": f"""AiplatTokenUsage() {where}
| summarize Calls = count(), Prompt = sum(PromptTokens), Cached = sum(CachedTokens), Completion = sum(CompletionTokens),
    Reasoning = sum(ReasoningTokens), Total = sum(TotalTokens), Throttled = countif(Status == 429), CostUsd = round(sum(CostUsd), 4)
    by App = {APP}, User = {USER}, Model
| order by Total desc | take 50""",
        "tokens_by_model": f"""AiplatTokenUsage() {where} | summarize Tokens = sum(TotalTokens) by Label = Model | where Tokens > 0 | order by Tokens desc""",
        "auth_failures": f"""AiplatAuthentication() {where} | where AuthOutcome == 'failure' or ExchangeOutcome in ('refused', 'error')
| summarize Count = count() by Label = strcat(EnforcementPoint, ': ', iff(AuthOutcome == 'failure', AuthFailureReason, strcat('exchange ', ExchangeOutcome, ' ', EntraErrorCode)))
| order by Count desc""",
        "denials": f"""AiplatAuthorization() {where} | where Decision == 'deny'
| summarize Count = count() by Label = strcat(EnforcementPoint, ': ', Rule, iff(isnotempty(Resource), strcat(' (', Resource, ')'), ''))
| order by Count desc""",
        "mcp_tools": f"""AiplatMcpUsage() {where} | where McpMethod == 'tools/call'
| summarize Calls = count(), Denied = countif(GatewayOutcome == 'deny'), Redactions = sum(Redactions), P95Ms = percentile(DurationMs, 95)
    by Server, Tool, ToolClass
| order by Calls desc""",
        "recent": f"""AiplatRequests() {where} | top 50 by TimeGenerated desc
| project TimeGenerated, Api, Target = coalesce(Server, Resource), Status, AuthOutcome, AuthFailureReason, AuthzDecision, AuthzRule,
    App = {APP}, User = {USER}, TotalTokens, GatewayOutcome, Tool, CorrelationId""",
        "health": f"""AiplatPipelineHealth() {where} | summarize arg_max(TimeGenerated, *) by Hub
| project TimeGenerated, Hub, Read, Ingested, EvidenceWritten, Quarantined, OutboxReplayed, MaxLagSeconds, LastError""",
        "missing": """AiplatReconciliation() | where TimeGenerated < ago(10m) | summarize Missing = count()""",
    }


def call_queries(correlation: str) -> dict[str, str]:
    """Everything the logs hold about one call. The ID is validated before it is put in a query."""
    if not CORRELATION.match(correlation):
        raise ValueError("not a correlation ID")
    return {
        "edge": f"AiplatEdge_CL | where CorrelationId == '{correlation}' | summarize arg_max(TimeGenerated, *) by EventId | project-away TenantId, Type",
        "gateway": f"AiplatGateway_CL | where CorrelationId == '{correlation}' | summarize arg_max(TimeGenerated, *) by EventId | project-away TenantId, Type",
        "evidence": f"AiplatEvidence_CL | where CorrelationId == '{correlation}' | summarize arg_max(TimeGenerated, *) by EventId | project TimeGenerated, Phase, Status, BlobName, Sha256, Bytes, ViaOutbox",
    }


def _plain(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value


def make_runner(workspace_id: str, credential: Any) -> Runner:
    """Runs one KQL query over the last `minutes` and returns rows as dicts."""
    from azure.monitor.query import LogsQueryStatus
    from azure.monitor.query.aio import LogsQueryClient

    client = LogsQueryClient(credential)

    async def run(query: str, minutes: int) -> list[dict[str, Any]]:
        response = await client.query_workspace(workspace_id, query, timespan=timedelta(minutes=minutes))
        if response.status != LogsQueryStatus.SUCCESS:
            raise RuntimeError(getattr(response, "partial_error", None) or "partial result")
        table = response.tables[0]
        names = [c if isinstance(c, str) else c.name for c in table.columns]
        return [{name: _plain(value) for name, value in zip(names, row)} for row in table.rows]

    return run


def _explain(error: BaseException) -> str:
    text = str(error).lower()
    if any(word in text for word in ("unauthorized", "403", "forbidden", "authorizationfailed")):
        return "Log Analytics refused the query: you need at least Log Analytics Reader on the zone workspace."
    if "could not be found" in text or "failed to resolve" in text:
        return "The Aiplat functions or tables are missing: apply the ai_platform shared stack."
    return f"Query failed: {type(error).__name__}: {str(error)[:200]}"


async def _sections(run: Runner, queries: dict[str, str], minutes: int) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
    async def one(name: str, query: str) -> tuple[str, list[dict[str, Any]] | None, str | None]:
        try:
            return name, await run(query, minutes), None
        except Exception as error:  # each section fails alone; the tab shows why
            log.warning("usage query %s failed: %s", name, error)
            return name, None, _explain(error)

    results = await asyncio.gather(*(one(name, query) for name, query in queries.items()))
    return ({name: rows for name, rows, _ in results if rows is not None}, {name: error for name, _, error in results if error})


def make_router(run: Runner | None, workspace: str, env: str, clock: Callable[[], float] = time.monotonic) -> APIRouter:
    """run None: the tab explains what to configure instead of querying."""
    if not ENVIRONMENT.match(env):
        raise ValueError(f"environment {env!r} is not a plain name")
    router = APIRouter()
    cache: dict[int, tuple[float, dict[str, Any]]] = {}

    def base(minutes: int) -> dict[str, Any]:
        return {"workspace": workspace, "environment": env, "minutes": minutes}

    @router.get("/api/usage")
    async def usage(minutes: int = 1440) -> dict[str, Any]:
        if minutes not in WINDOWS:
            raise HTTPException(422, f"minutes must be one of {', '.join(map(str, WINDOWS))}.")
        if run is None:
            return {**base(minutes), "configured": False, "sections": {}, "errors": {},
                    "message": "Set LOG_ANALYTICS_WORKSPACE_ID (the zone workspace's ID) in backend/.env, then restart the server."}
        cached = cache.get(minutes)
        if cached and clock() - cached[0] < CACHE_SECONDS:
            return cached[1]
        sections, errors = await _sections(run, overview_queries(env), minutes)
        result = {**base(minutes), "configured": True, "sections": sections, "errors": errors}
        cache[minutes] = (clock(), result)
        return result

    @router.get("/api/usage/call/{correlation}")
    async def call(correlation: str) -> dict[str, Any]:
        if run is None:
            raise HTTPException(409, "Set LOG_ANALYTICS_WORKSPACE_ID in backend/.env first.")
        try:
            queries = call_queries(correlation)
        except ValueError as error:
            raise HTTPException(422, "Not a correlation ID.") from error
        sections, errors = await _sections(run, queries, WINDOWS[-1])
        return {**base(WINDOWS[-1]), "correlation": correlation, "sections": sections, "errors": errors}

    return router
