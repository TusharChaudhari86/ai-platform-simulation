"""Audit tab API: what the platform recorded in the audit hubs (plan D7), newest first.

Since the logging plan, every event is a CloudEvent with APIM's request ID as `correlationid`:
- mcp-gateway: capture events (`com.aiplat.capture.request|response|refused.v1`, the full
  request and answer) and one call event per call (`com.aiplat.gateway.call.v1`, step verdicts,
  tool, token usage, no content);
- APIM: one edge event per request (`com.aiplat.edge.request.v1`: authentication, token
  exchange, authorization, token usage);
- grant_access.py: access-change events (`com.aiplat.access.change.v1`).
Events written before the logging plan (gateway `phase`/`payload`, APIM `requestId`) are still shown.

The first request starts one reader per hub that stays connected: it reads the last day
(the hubs' retention in DEV), then follows new events, so the tab answers from memory and
shows calls as they happen. Opening an Event Hubs connection from a laptop takes seconds;
this pays it once.

Reads with your Azure CLI sign-in. Needs Azure Event Hubs Data Receiver on the namespace
and your IP in the namespace firewall: ai_platform `operator_access_enabled` gives both to
`operator_object_ids` from `operator_ips`. Read only: no checkpoints, so reading never moves
or removes anything, and the gateway keeps writing as before.
"""

import asyncio
import json
import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from fastapi import APIRouter, HTTPException

log = logging.getLogger(__name__)

WINDOWS = (15, 60, 360, 1440)  # minutes; the tab reads the last day (hubs keep 7 days in DEV)
MAX_EVENTS = 2000  # kept per hub, newest; older ones are dropped
BODY_CHARS = 20_000  # text shown for a body that is not JSON
BACKLOG = timedelta(days=1)  # read from this far back when a reader starts
IDLE_SECONDS = 5  # a quiet reader reports in this often, so the tab knows it is live


@dataclass(frozen=True)
class RawEvent:
    hub: str
    partition: str
    sequence: int
    enqueued: datetime
    body: bytes


@dataclass(frozen=True)
class HubView:
    """One hub as the reader sees it now. status: connecting, live or error."""

    events: tuple[RawEvent, ...]
    status: str
    error: str | None = None
    full: bool = False  # MAX_EVENTS reached: older events were dropped


class Feed(Protocol):
    def ensure_started(self) -> None: ...

    def view(self, hub: str) -> HubView: ...


# --- one event as the UI shows it -------------------------------------------------------


def _short(text: Any, size: int = 160) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[: size - 1] + "…"


def _gateway_summary(event: dict[str, Any]) -> str:
    phase, payload = event.get("phase"), event.get("payload")
    if "payload_blob" in event:
        return f"payload in outbox: {event['payload_blob']}"
    if phase == "refused":
        return _short(f"{event.get('step')}: {event.get('reason')}")
    if phase == "response":
        redactions = event.get("redactions") or 0
        return f"{event.get('status')}" + (f", {redactions} redaction(s)" if redactions else "")
    if isinstance(payload, dict) and isinstance(payload.get("messages"), list) and payload["messages"]:
        last = payload["messages"][-1]
        if isinstance(last, dict):
            return _short(f"{last.get('role')}: {last.get('content')}")
    if isinstance(payload, dict) and "method" in payload:
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        return _short(" ".join(str(part) for part in (payload["method"], params.get("name")) if part))
    return ""


def _gateway_fields(event: dict[str, Any]) -> dict[str, Any]:
    caller = event.get("caller") if isinstance(event.get("caller"), dict) else None
    who = " ".join(str(part) for part in (caller.get("kind"), caller.get("user_oid")) if part) if caller else ""
    return {"source": "gateway", "correlation_id": event.get("id"), "phase": event.get("phase"), "status": event.get("status"),
            "target": event.get("target"), "path": event.get("path"), "caller": who, "client_app": event.get("client_app") or "",
            "summary": _gateway_summary(event)}


def _apim_fields(event: dict[str, Any]) -> dict[str, Any]:
    route = f"{event.get('method')} {event.get('path')}"
    usage = event.get("usage") if isinstance(event.get("usage"), dict) else {}
    if event.get("error"):
        summary = _short(f"{route}: {event['error']}")
    else:
        summary = route + (f", {usage['total_tokens']} tokens" if usage.get("total_tokens") is not None else "")
    caller = str(event.get("callerId") or "") + (f" (user {event['userId']})" if event.get("userId") else "")
    return {"source": "apim", "correlation_id": event.get("requestId"), "phase": "error" if event.get("error") else "response",
            "status": event.get("status"), "target": event.get("path"), "path": "llm", "caller": caller,
            "client_app": event.get("callerId") or "", "summary": summary}


# --- CloudEvents (logging plan) ----------------------------------------------------------

CAPTURE_PREFIX = "com.aiplat.capture."
EDGE = "com.aiplat.edge.request.v1"
CALL = "com.aiplat.gateway.call.v1"
ACCESS = "com.aiplat.access.change.v1"


def _caller(data: dict[str, Any]) -> str:
    return " ".join(str(part) for part in (data.get("caller_kind"), data.get("user_oid")) if part)


def _tokens(usage: Any) -> str:
    if isinstance(usage, dict) and usage.get("total_tokens") is not None:
        return f"{usage['total_tokens']} tokens"
    return ""


def _capture_fields(event: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    phase = event["type"][len(CAPTURE_PREFIX):].split(".")[0]
    legacy = {"id": event.get("correlationid"), "phase": phase, **data}
    return {"source": "gateway", "kind": "capture", "correlation_id": event.get("correlationid"), "phase": phase,
            "status": data.get("status"), "target": data.get("target"), "path": data.get("api"), "caller": _caller(data),
            "client_app": data.get("app_id") or "", "summary": _gateway_summary(legacy)}


def _call_fields(event: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    outcome = data.get("outcome", "")
    parts = [outcome + (f" at {data['deny_step']}" if data.get("deny_step") else "")]
    if data.get("tool"):
        parts.append(f"{data['tool']} ({data.get('tool_class') or '?'})")
    elif data.get("mcp_method"):
        parts.append(str(data["mcp_method"]))
    findings = data.get("policy_findings") or {}
    if findings:
        parts.append("findings " + ", ".join(f"{k} {v}" for k, v in findings.items()))
    if data.get("redactions"):
        parts.append(f"{data['redactions']} redaction(s)")
    parts.append(_tokens(data.get("usage")))
    if data.get("duration_ms") is not None:
        parts.append(f"{data['duration_ms']} ms")
    return {"source": "gateway", "kind": "call", "correlation_id": event.get("correlationid"),
            "phase": "denied" if outcome == "deny" else "call", "status": data.get("deny_status") or data.get("upstream_status"),
            "target": data.get("target"), "path": data.get("api"), "caller": _caller(data), "client_app": data.get("app_id") or "",
            "summary": _short(", ".join(p for p in parts if p))}


def _edge_fields(event: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    auth = data.get("auth") if isinstance(data.get("auth"), dict) else {}
    authz = data.get("authz") if isinstance(data.get("authz"), dict) else {}
    exchange = data.get("exchange") if isinstance(data.get("exchange"), dict) else {}
    if auth.get("outcome") == "failure":
        parts = [f"sign-in failed: {auth.get('failure_reason') or 'invalid token'}"]
    else:
        parts = [f"{authz.get('decision') or 'no decision'}" + (f" by {authz['rule']}" if authz.get("rule") else "")]
    if exchange.get("outcome") and exchange.get("outcome") != "success":
        parts.append(f"exchange {exchange['outcome']}" + (f" (Entra {exchange['entra_error_code']})" if exchange.get("entra_error_code") else ""))
    parts.append(_tokens(data.get("usage")))
    if data.get("duration_ms") is not None:
        parts.append(f"{data['duration_ms']} ms")
    who = auth.get("user_upn") or auth.get("user_oid") or ""
    caller = " ".join(str(part) for part in (auth.get("token_kind"), who) if part)
    denied = authz.get("decision") == "deny" or auth.get("outcome") == "failure"
    return {"source": "apim", "kind": "edge", "correlation_id": event.get("correlationid"), "phase": "denied" if denied else "edge",
            "status": data.get("status"), "target": data.get("server") or authz.get("resource") or None, "path": data.get("api"),
            "caller": caller, "client_app": auth.get("app_id") or "", "summary": _short(", ".join(p for p in parts if p))}


def _access_fields(event: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    summary = f"{data.get('action')} {data.get('member_upn') or data.get('member_oid')}: {data.get('result')}, reason {data.get('reason')}"
    return {"source": "access", "kind": "access", "correlation_id": event.get("correlationid"), "phase": data.get("action"),
            "status": None, "target": data.get("group_name"), "path": None, "caller": data.get("operator_oid") or "",
            "client_app": "", "summary": _short(summary)}


def _cloud_event_fields(body: dict[str, Any]) -> dict[str, Any] | None:
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    kind = str(body.get("type", ""))
    if kind.startswith(CAPTURE_PREFIX):
        return _capture_fields(body, data)
    return {CALL: _call_fields, EDGE: _edge_fields, ACCESS: _access_fields}.get(kind, lambda *_: None)(body, data)


def to_record(raw: RawEvent) -> dict[str, Any]:
    """Where the event is stored, the fields the table shows, and the full body."""
    where = {"hub": raw.hub, "partition": raw.partition, "sequence": raw.sequence, "enqueued_at": raw.enqueued.isoformat(),
             "size": len(raw.body)}
    try:
        body = json.loads(raw.body)
    except ValueError:
        body = None
    fields = _cloud_event_fields(body) if isinstance(body, dict) and body.get("specversion") else None
    if fields is not None:
        pass
    elif isinstance(body, dict) and "phase" in body and "id" in body:
        fields = {**_gateway_fields(body), "kind": "legacy"}
    elif isinstance(body, dict) and "requestId" in body:
        fields = {**_apim_fields(body), "kind": "legacy"}
    else:
        text = raw.body.decode("utf-8", "replace")
        return {**where, "source": "unknown", "kind": "unknown", "correlation_id": None, "phase": None, "status": None, "target": None, "path": None,
                "caller": "", "client_app": "", "summary": _short(text), "body": None, "text": text[:BODY_CHARS],
                "cut": len(text) > BODY_CHARS}
    return {**where, **fields, "body": body, "text": None, "cut": False}


# --- following a hub -------------------------------------------------------------------


@dataclass
class _HubState:
    events: deque[RawEvent]
    status: str = "connecting"
    error: str | None = None
    task: asyncio.Task[None] | None = None


class EventHubFeed:
    """One long-lived reader per hub, started on first use and restarted if it stops."""

    def __init__(self, namespace: str, hubs: list[str], credential: Any) -> None:
        self.fqdn = namespace if "." in namespace else f"{namespace}.servicebus.windows.net"
        self.credential = credential
        self.states = {hub: _HubState(deque(maxlen=MAX_EVENTS)) for hub in hubs}

    def ensure_started(self) -> None:
        for hub, state in self.states.items():
            if state.task is None or state.task.done():
                state.events.clear()  # a restarted reader reads the backlog again
                state.task = asyncio.get_running_loop().create_task(self._follow(hub, state), name=f"audit-{hub}")

    def view(self, hub: str) -> HubView:
        state = self.states[hub]
        return HubView(tuple(state.events), state.status, state.error, len(state.events) == MAX_EVENTS)

    async def _follow(self, hub: str, state: _HubState) -> None:
        from azure.eventhub.aio import EventHubConsumerClient

        async def on_event(context: Any, event: Any) -> None:
            state.status, state.error = "live", None  # None: the partition is quiet, the reader is fine
            if event is not None:
                body = event.body if isinstance(event.body, bytes) else b"".join(event.body)  # data body: chunks of bytes
                state.events.append(RawEvent(hub, context.partition_id, event.sequence_number, event.enqueued_time, body))

        async def on_error(_context: Any, error: Exception) -> None:
            # The client retries by itself; until it succeeds the tab shows why.
            log.warning("audit reader %s: %s", hub, error)
            state.status, state.error = "error", _explain(error)

        client = EventHubConsumerClient(fully_qualified_namespace=self.fqdn, eventhub_name=hub, consumer_group="$Default",
                                        credential=self.credential)
        try:
            async with client:
                await client.receive(on_event, on_error=on_error, starting_position=datetime.now(UTC) - BACKLOG,
                                     max_wait_time=IDLE_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # the next request starts a new reader
            log.warning("audit reader %s stopped: %s", hub, error)
            state.status, state.error = "error", _explain(error)


def _explain(error: BaseException) -> str:
    text = str(error).lower()
    if any(word in text for word in ("unauthorized", "401", "forbidden", "403")):
        return ("Event Hubs refused the read. You need Azure Event Hubs Data Receiver on the namespace and your IP in its "
                "firewall: ai_platform operator_access_enabled with your object ID in operator_object_ids and IP in "
                "operator_ips, then ./tf dev data apply.")
    if isinstance(error, TimeoutError) or "timeout" in text or "timed out" in text:
        return "Event Hubs did not answer in time. Is your current IP in operator_ips, and are you online?"
    return f"Event Hubs read failed: {type(error).__name__}."


# --- the endpoint -----------------------------------------------------------------------


def make_router(feed: Feed | None, namespace: str, hubs: list[str], clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> APIRouter:
    """feed None (or no hubs): the tab explains what to configure instead of reading."""
    router = APIRouter()

    @router.get("/api/audit")
    async def audit(minutes: int = 60) -> dict[str, Any]:
        if minutes not in WINDOWS:
            raise HTTPException(422, f"minutes must be one of {', '.join(map(str, WINDOWS))}.")
        base = {"namespace": namespace, "hubs": hubs, "minutes": minutes, "read_at": clock().isoformat()}
        if feed is None or not hubs:
            return {**base, "configured": False, "events": [], "status": {}, "errors": {}, "truncated": [],
                    "message": "Set AUDIT_EVENTHUB_NAMESPACE (and AUDIT_HUBS) in backend/.env, then restart the server."}
        feed.ensure_started()
        since = clock() - timedelta(minutes=minutes)
        views = {hub: feed.view(hub) for hub in hubs}
        events = sorted((to_record(event) for view in views.values() for event in view.events if event.enqueued >= since),
                        key=lambda record: (record["enqueued_at"], record["sequence"]), reverse=True)
        return {**base, "configured": True, "events": events,
                "status": {hub: view.status for hub, view in views.items()},
                "errors": {hub: view.error for hub, view in views.items() if view.error},
                "truncated": [hub for hub, view in views.items() if view.full]}

    return router
