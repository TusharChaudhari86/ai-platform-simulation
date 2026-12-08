"""Audit tab API with a fake Event Hubs source (no Azure)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import azure.eventhub.aio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_platform_simulation.api.audit import BODY_CHARS, EventHubFeed, HubView, RawEvent, make_router, to_record

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def raw(body: Any, minutes_ago: int = 1, hub: str = "evh-mcp-exchanges", sequence: int = 1) -> RawEvent:
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    return RawEvent(hub=hub, partition="0", sequence=sequence, enqueued=NOW - timedelta(minutes=minutes_ago), body=data)


GATEWAY_REQUEST = {"id": "c-1", "phase": "request", "path": "mcp", "target": "platform-tools", "client_app": "frontend",
                   "caller": None, "steps": "", "payload": {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "search_runbooks"}}}
GATEWAY_RESPONSE = {"id": "c-1", "phase": "response", "path": "mcp", "target": "platform-tools", "client_app": "frontend",
                    "caller": {"kind": "user", "user_oid": "u1"}, "steps": "capture=hub;access=user", "status": 200, "redactions": 2, "payload": {}}
APIM_EVENT = {"time": "2026-12-03T11:59:00Z", "requestId": "c-2", "callerId": "frontend", "userId": "u1", "method": "POST",
              "path": "/ai/llm/deployments/gpt-5-mini/chat/completions", "status": 200, "usage": {"total_tokens": 42}}


# --- to_record: one event as the UI shows it ------------------------------------------


def test_gateway_request_names_the_tool() -> None:
    record = to_record(raw(GATEWAY_REQUEST))
    assert record["source"] == "gateway"
    assert record["correlation_id"] == "c-1"
    assert record["phase"] == "request"
    assert record["target"] == "platform-tools"
    assert record["summary"] == "tools/call search_runbooks"
    assert record["body"] == GATEWAY_REQUEST


def test_gateway_llm_request_shows_the_last_prompt() -> None:
    event = {**GATEWAY_REQUEST, "path": "llm", "target": "gpt-5-mini",
             "payload": {"messages": [{"role": "system", "content": "be brief"}, {"role": "user", "content": "Reply with exactly: ok"}]}}
    assert to_record(raw(event))["summary"] == "user: Reply with exactly: ok"


def test_gateway_response_shows_status_caller_and_redactions() -> None:
    record = to_record(raw(GATEWAY_RESPONSE))
    assert record["status"] == 200
    assert record["caller"] == "user u1"
    assert record["summary"] == "200, 2 redaction(s)"


def test_gateway_refusal_shows_the_reason() -> None:
    event = {**GATEWAY_REQUEST, "phase": "refused", "step": "policy", "status": 403, "reason": "A secret in the prompt."}
    record = to_record(raw(event))
    assert record["status"] == 403
    assert record["summary"] == "policy: A secret in the prompt."


def test_large_payload_points_at_the_outbox() -> None:
    event = {k: v for k, v in GATEWAY_REQUEST.items() if k != "payload"} | {"payload_blob": "evh-mcp-exchanges/2026/12/03/c-1-request.json"}
    assert to_record(raw(event))["summary"] == "payload in outbox: evh-mcp-exchanges/2026/12/03/c-1-request.json"


def test_apim_event_uses_its_request_id_as_correlation() -> None:
    record = to_record(raw(APIM_EVENT, hub="evh-llm-requests"))
    assert record["source"] == "apim"
    assert record["correlation_id"] == "c-2"
    assert record["phase"] == "response"
    assert record["caller"] == "frontend (user u1)"
    assert record["summary"] == "POST /ai/llm/deployments/gpt-5-mini/chat/completions, 42 tokens"


def test_apim_error_event() -> None:
    event = {k: v for k, v in APIM_EVENT.items() if k not in ("usage", "userId")} | {"status": 500, "error": "Backend timeout"}
    record = to_record(raw(event, hub="evh-llm-requests"))
    assert record["phase"] == "error"
    assert record["summary"] == "POST /ai/llm/deployments/gpt-5-mini/chat/completions: Backend timeout"


def test_non_json_body_is_shown_as_text_and_cut() -> None:
    record = to_record(raw(b"x" * (BODY_CHARS + 50)))
    assert record["source"] == "unknown"
    assert record["body"] is None
    assert len(record["text"]) == BODY_CHARS
    assert record["cut"] is True


def test_record_carries_where_it_was_stored() -> None:
    record = to_record(raw(GATEWAY_REQUEST, minutes_ago=5, sequence=7))
    assert record["hub"] == "evh-mcp-exchanges"
    assert (record["partition"], record["sequence"]) == ("0", 7)
    assert record["enqueued_at"] == "2026-12-03T11:55:00+00:00"


# --- the endpoint ---------------------------------------------------------------------


class FakeFeed:
    def __init__(self, views: dict[str, HubView]) -> None:
        self.views, self.starts = views, 0

    def ensure_started(self) -> None:
        self.starts += 1

    def view(self, hub: str) -> HubView:
        return self.views.get(hub, HubView((), "live"))


HUBS = ["evh-mcp-exchanges", "evh-llm-requests"]


def client(feed: FakeFeed | None, hubs: list[str] = HUBS) -> TestClient:
    app = FastAPI()
    app.include_router(make_router(feed, "evhns-test", hubs, clock=lambda: NOW))
    return TestClient(app)


def live(*events: RawEvent) -> HubView:
    return HubView(events, "live")


def test_every_hub_in_the_window_newest_first() -> None:
    feed = FakeFeed({"evh-mcp-exchanges": live(raw(GATEWAY_REQUEST, 9), raw(GATEWAY_RESPONSE, 2), raw(GATEWAY_REQUEST, 20)),
                     "evh-llm-requests": live(raw(APIM_EVENT, 5, hub="evh-llm-requests"))})
    body = client(feed).get("/api/audit?minutes=15").json()
    assert body["configured"] is True
    assert body["namespace"] == "evhns-test"
    assert body["hubs"] == HUBS
    assert [e["enqueued_at"][11:16] for e in body["events"]] == ["11:58", "11:55", "11:51"]  # 20 minutes ago is outside
    assert [e["source"] for e in body["events"]] == ["gateway", "apim", "gateway"]
    assert body["status"] == {"evh-mcp-exchanges": "live", "evh-llm-requests": "live"}
    assert body["errors"] == {}
    assert body["truncated"] == []
    assert feed.starts == 1


def test_default_window_is_one_hour() -> None:
    feed = FakeFeed({"evh-mcp-exchanges": live(raw(GATEWAY_REQUEST, 59), raw(GATEWAY_REQUEST, 61))})
    body = client(feed).get("/api/audit").json()
    assert body["minutes"] == 60
    assert len(body["events"]) == 1


def test_only_listed_windows_are_accepted() -> None:
    assert client(FakeFeed({})).get("/api/audit?minutes=100000").status_code == 422


def test_a_failing_hub_reports_why_and_the_other_still_shows() -> None:
    feed = FakeFeed({"evh-mcp-exchanges": HubView((), "error", "Event Hubs refused the read."),
                     "evh-llm-requests": live(raw(APIM_EVENT, hub="evh-llm-requests"))})
    body = client(feed).get("/api/audit").json()
    assert body["status"]["evh-mcp-exchanges"] == "error"
    assert body["errors"] == {"evh-mcp-exchanges": "Event Hubs refused the read."}
    assert len(body["events"]) == 1


def test_a_reader_still_connecting_is_reported() -> None:
    body = client(FakeFeed({"evh-llm-requests": HubView((), "connecting")})).get("/api/audit").json()
    assert body["status"]["evh-llm-requests"] == "connecting"


def test_reports_hubs_that_dropped_older_events() -> None:
    body = client(FakeFeed({"evh-llm-requests": HubView((), "live", full=True)})).get("/api/audit").json()
    assert body["truncated"] == ["evh-llm-requests"]


def test_not_configured_says_what_to_set() -> None:
    body = client(None, hubs=[]).get("/api/audit").json()
    assert body["configured"] is False
    assert "AUDIT_EVENTHUB_NAMESPACE" in body["message"]
    assert body["events"] == []


# --- the reader, with a fake Event Hubs client -----------------------------------------



class FakeConsumer:
    script: list[Any] = []  # what receive() does: ("event", partition, sequence, body) | ("idle", p) | ("error", text) | ("raise", text)
    made: list[dict[str, Any]] = []

    def __init__(self, **kwargs: Any) -> None:
        FakeConsumer.made.append(kwargs)

    async def __aenter__(self) -> "FakeConsumer":
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def receive(self, on_event: Any, on_error: Any, starting_position: datetime, max_wait_time: float) -> None:
        for step in FakeConsumer.script:
            if step[0] == "event":
                event = SimpleNamespace(sequence_number=step[2], enqueued_time=NOW, body=iter([step[3][:3], step[3][3:]]))
                await on_event(SimpleNamespace(partition_id=step[1]), event)
            elif step[0] == "idle":
                await on_event(SimpleNamespace(partition_id=step[1]), None)
            elif step[0] == "error":
                await on_error(SimpleNamespace(partition_id="0"), RuntimeError(step[1]))
            else:
                raise RuntimeError(step[1])


@pytest.fixture
def consumer(monkeypatch: pytest.MonkeyPatch) -> type[FakeConsumer]:
    FakeConsumer.script, FakeConsumer.made = [], []
    monkeypatch.setattr(azure.eventhub.aio, "EventHubConsumerClient", FakeConsumer)
    return FakeConsumer


async def run_feed(feed: EventHubFeed) -> None:
    feed.ensure_started()
    await asyncio.gather(*(state.task for state in feed.states.values() if state.task))


def test_feed_keeps_events_and_reports_live(consumer: type[FakeConsumer]) -> None:
    consumer.script = [("event", "0", 4, b'{"id":"c-1","phase":"request"}'), ("idle", "1")]
    feed = EventHubFeed("evhns-test", ["evh-mcp-exchanges"], credential="cred")
    asyncio.run(run_feed(feed))
    view = feed.view("evh-mcp-exchanges")
    assert view.status == "live" and view.error is None
    assert [(e.partition, e.sequence, e.body) for e in view.events] == [("0", 4, b'{"id":"c-1","phase":"request"}')]
    assert consumer.made[0]["fully_qualified_namespace"] == "evhns-test.servicebus.windows.net"
    assert consumer.made[0]["consumer_group"] == "$Default"


def test_feed_explains_a_refused_read(consumer: type[FakeConsumer]) -> None:
    consumer.script = [("error", "Unauthorized access. 'Listen' claim(s) are required")]
    feed = EventHubFeed("evhns-test", ["evh-mcp-exchanges"], credential="cred")
    asyncio.run(run_feed(feed))
    view = feed.view("evh-mcp-exchanges")
    assert view.status == "error"
    assert "Data Receiver" in (view.error or "")


def test_a_stopped_reader_is_restarted_on_the_next_request(consumer: type[FakeConsumer]) -> None:
    consumer.script = [("event", "0", 1, b"{}"), ("raise", "connection lost")]
    feed = EventHubFeed("evhns-test", ["evh-mcp-exchanges"], credential="cred")

    async def twice() -> None:
        await run_feed(feed)
        assert feed.view("evh-mcp-exchanges").error == "Event Hubs read failed: RuntimeError."
        consumer.script = [("idle", "0")]
        await run_feed(feed)

    asyncio.run(twice())
    view = feed.view("evh-mcp-exchanges")
    assert len(consumer.made) == 2
    assert view.status == "live" and view.events == ()  # the new reader reads the backlog itself


# --- CloudEvents (logging plan) -------------------------------------------------------------


def cloud(event_type: str, source: str, data: dict[str, Any], correlation: str = "c-9") -> dict[str, Any]:
    return {"specversion": "1.0", "id": "e-1", "source": f"/aiplat/dev/{source}", "type": event_type, "time": "2026-12-03T11:59:00Z",
            "correlationid": correlation, "environment": "dev", "datacontenttype": "application/json", "data": data}


def test_edge_event_shows_the_decision_and_tokens() -> None:
    record = to_record(raw(cloud("com.aiplat.edge.request.v1", "apim", {
        "api": "llm", "status": 200, "duration_ms": 812, "server": "",
        "auth": {"outcome": "success", "token_kind": "app", "app_id": "app-1", "user_oid": "", "user_upn": ""},
        "exchange": {"mode": "cached", "outcome": "success", "entra_error_code": ""},
        "authz": {"decision": "allow", "rule": "app-role", "resource_type": "model", "resource": "gpt-5-mini"},
        "usage": {"model": "gpt-5-mini", "total_tokens": 87}})))
    assert (record["source"], record["kind"], record["phase"], record["correlation_id"]) == ("apim", "edge", "edge", "c-9")
    assert record["target"] == "gpt-5-mini" and record["client_app"] == "app-1"
    assert record["summary"] == "allow by app-role, 87 tokens, 812 ms"


def test_failed_sign_in_and_denials_read_as_denied() -> None:
    failed = to_record(raw(cloud("com.aiplat.edge.request.v1", "apim", {
        "api": "mcp", "status": 401, "server": "echo", "auth": {"outcome": "failure", "failure_reason": "TokenNotPresent"},
        "authz": {"decision": "", "rule": "", "resource": "echo"}})))
    assert failed["phase"] == "denied" and failed["summary"].startswith("sign-in failed: TokenNotPresent") and failed["target"] == "echo"
    refused = to_record(raw(cloud("com.aiplat.edge.request.v1", "apim", {
        "api": "llm", "status": 403, "auth": {"outcome": "success", "token_kind": "user", "user_upn": "a@b.example"},
        "exchange": {"mode": "new", "outcome": "refused", "entra_error_code": "501051"},
        "authz": {"decision": "deny", "rule": "exchange-refused", "resource": "gpt-5-mini"}})))
    assert refused["phase"] == "denied" and "exchange refused (Entra 501051)" in refused["summary"] and refused["caller"] == "user a@b.example"


def test_capture_events_keep_the_old_summaries() -> None:
    record = to_record(raw(cloud("com.aiplat.capture.request.v1", "mcp-gateway", {
        "api": "mcp", "target": "platform-tools", "caller_kind": "", "app_id": "frontend", "user_oid": "",
        "payload": {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "search_runbooks"}}})))
    assert (record["source"], record["kind"], record["phase"], record["summary"]) == ("gateway", "capture", "request", "tools/call search_runbooks")


def test_call_event_lists_what_each_step_decided() -> None:
    record = to_record(raw(cloud("com.aiplat.gateway.call.v1", "mcp-gateway", {
        "api": "mcp", "target": "platform-tools", "tool": "search_runbooks", "tool_class": "read", "outcome": "deny",
        "deny_step": "policy", "deny_status": 403, "policy_findings": {"secret": 1}, "steps": {}, "duration_ms": 40})))
    assert record["phase"] == "denied" and record["status"] == 403
    assert record["summary"] == "deny at policy, search_runbooks (read), findings secret 1, 40 ms"


def test_access_change_event() -> None:
    record = to_record(raw(cloud("com.aiplat.access.change.v1", "grant-access", {
        "action": "add", "group_name": "RES-AIPLAT-DEV-LLM", "member_oid": "u-1", "member_upn": "j@b.example",
        "operator_oid": "op-1", "reason": "REQ-1", "result": "success"}), hub="evh-llm-requests"))
    assert (record["source"], record["phase"], record["target"], record["caller"]) == ("access", "add", "RES-AIPLAT-DEV-LLM", "op-1")
    assert record["summary"] == "add j@b.example: success, reason REQ-1"


def test_unknown_cloud_event_type_is_shown_raw() -> None:
    assert to_record(raw(cloud("com.other.thing.v1", "apim", {})))["source"] == "unknown"
