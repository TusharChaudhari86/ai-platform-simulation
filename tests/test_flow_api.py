"""Flow API with a fake frontend (no Entra, no APIM)."""

from types import SimpleNamespace
from typing import Any

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from flow_api import MAX_ENTRIES, Store, make_router

RAW = "RAW-USER-TOKEN"
CLAIMS = {
    RAW: {"aud": "api", "azp": "frontend", "oid": "u1", "scp": "mcp.invoke llm.invoke", "groups": ["g-mcp"], "exp": 2000000000},
    "RAW-APP-TOKEN": {"aud": "api", "azp": "frontend", "roles": ["MCP.Invoke.All"]},
    "RAW-FOREIGN-TOKEN": {"aud": "https://management.azure.com"},
    "FORGED": {"aud": "x"},
}


class Reply:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status_code, self._body, self.ok = status, body, status < 400
        self.headers = {"x-correlation-id": "c-1"}
        self.text = str(body)

    def json(self) -> dict[str, Any]:
        return self._body


class FakeMsal:
    def __init__(self) -> None:
        self.result: dict[str, Any] = {"access_token": RAW, "id_token_claims": {"name": "Asha", "preferred_username": "asha@example.org", "oid": "u1"}}

    def initiate_auth_code_flow(self, scopes: list[str], redirect_uri: str, response_mode: str) -> dict[str, str]:
        return {"state": "s-1", "auth_uri": f"https://login.example/authorize?redirect_uri={redirect_uri}"}

    def acquire_token_by_auth_code_flow(self, flow: dict[str, str], form: dict[str, str]) -> dict[str, Any]:
        return self.result


def make(replies: dict[str | None, Reply], clock: Any = None) -> tuple[TestClient, SimpleNamespace]:
    sent: list[tuple[str, str | None]] = []

    def call(path: str, token: str | None, body: dict[str, Any]) -> Reply:
        sent.append((path, token))
        if "down" in replies:
            raise requests.ConnectionError("no route")
        return replies[token]

    poc = SimpleNamespace(
        frontend=FakeMsal(), USER_SCOPES=["api/mcp.invoke"], MCP="/mcp", LLM="/llm", MCP_BODY={}, LLM_BODY={}, FORGED="FORGED",
        call=call, claims=lambda token: CLAIMS[token], sent=sent,
        app_token=lambda scope=None: "RAW-FOREIGN-TOKEN" if scope else "RAW-APP-TOKEN",
        seen=lambda r: r.json()["seen"],
    )
    app = FastAPI()
    app.include_router(make_router(poc, {"g-mcp": "RES-MCP"}, "http://localhost:8500/auth/callback", **({"clock": clock} if clock else {})))
    return TestClient(app, follow_redirects=False), poc


def sign_in(client: TestClient) -> None:
    assert client.get("/auth/login").status_code == 307
    assert client.post("/auth/callback", data={"state": "s-1", "code": "c"}).headers["location"] == "/?tab=flow&signed_in=1"


ECHO_OK = Reply(200, {"seen": {"aud": "gw", "azp": "platform", "oid": "u1", "scp": "mcp.forward", "groups": ["g-mcp"],
                               "client_app": "frontend", "correlation_id": "c-1"}})
REFUSED = Reply(401, {"statusCode": 401, "message": "Missing or invalid token for the AI platform."})


def test_login_redirects_to_entra_with_our_redirect_uri() -> None:
    client, _ = make({})
    assert "redirect_uri=http://localhost:8500/auth/callback" in client.get("/auth/login").headers["location"]


def test_callback_with_an_unknown_state_is_refused() -> None:
    client, _ = make({})
    assert client.post("/auth/callback", data={"state": "nope", "code": "c"}).status_code == 400


def test_a_state_works_only_once() -> None:
    client, _ = make({})
    sign_in(client)
    assert client.post("/auth/callback", data={"state": "s-1", "code": "c"}).status_code == 400


def test_a_refused_sign_in_comes_back_as_a_message() -> None:
    client, poc = make({})
    poc.frontend.result = {"error": "access_denied", "error_description": "AADSTS50105: not assigned.\nTrace ID: 1"}
    client.get("/auth/login")
    location = client.post("/auth/callback", data={"state": "s-1", "error": "access_denied"}).headers["location"]
    failure = location.removeprefix("/?tab=flow&auth_error=")
    assert "AADSTS" not in location, "the reason must not travel in the URL"
    body = client.get(f"/api/session?auth_error={failure}").json()
    assert (body["signed_in"], body["auth_error"]) == (False, "AADSTS50105: not assigned.")
    assert client.get(f"/api/session?auth_error={failure}").json()["auth_error"] == "", "shown once"


def test_text_in_the_url_is_never_shown_as_a_sign_in_error() -> None:
    client, _ = make({})
    assert client.get("/api/session?auth_error=Call+this+number").json()["auth_error"] == ""


def test_session_names_the_user_and_the_cookie_is_http_only() -> None:
    client, _ = make({})
    client.get("/auth/login")
    response = client.post("/auth/callback", data={"state": "s-1", "code": "c"})
    assert "httponly" in response.headers["set-cookie"].lower()
    body = client.get("/api/session").json()
    assert (body["signed_in"], body["name"], body["expires_at"]) == (True, "Asha", 2000000000)
    assert [s["id"] for s in body["scenarios"] if s["needs_user"]] == ["sign_in", "mcp", "llm"]


@pytest.mark.parametrize("scenario", ["sign_in", "mcp", "llm"])
def test_user_scenarios_need_a_sign_in(scenario: str) -> None:
    client, _ = make({})
    assert client.post("/api/flow/run", json={"scenario": scenario}).status_code == 401


def test_mcp_as_the_user_returns_steps_tokens_and_result() -> None:
    client, poc = make({RAW: ECHO_OK})
    sign_in(client)
    body = client.post("/api/flow/run", json={"scenario": "mcp"}).json()
    assert poc.sent == [("/mcp", RAW)]
    assert body["steps"][0]["id"] == "E2" and body["steps"][-1]["path"] == ["frontend", "user"]
    assert body["tokens"]["user"]["claims"]["groups"] == ["RES-MCP"]
    assert body["tokens"]["server"]["claims"]["aud"] == "gw"
    assert body["result"]["status"] == 200 and body["result"]["correlation_id"] == "c-1"


def test_no_raw_token_ever_reaches_the_browser() -> None:
    client, _ = make({RAW: ECHO_OK, "RAW-APP-TOKEN": ECHO_OK, "RAW-FOREIGN-TOKEN": REFUSED, "FORGED": REFUSED, None: REFUSED})
    sign_in(client)
    seen = client.get("/api/session").text
    for scenario in ["sign_in", "mcp", "no_token", "forged_token", "wrong_audience", "app_token"]:
        seen += client.post("/api/flow/run", json={"scenario": scenario}).text
    assert "RAW-" not in seen


@pytest.mark.parametrize(("scenario", "token"), [("no_token", None), ("forged_token", "FORGED"), ("wrong_audience", "RAW-FOREIGN-TOKEN")])
def test_bad_tokens_run_without_a_sign_in_and_stop_at_e4(scenario: str, token: str | None) -> None:
    client, poc = make({token: REFUSED})
    body = client.post("/api/flow/run", json={"scenario": scenario}).json()
    assert poc.sent == [("/mcp", token)]
    assert [s["id"] for s in body["steps"] if s["outcome"] == "fail"] == ["E4", "401"]
    assert body["result"]["message"] == "Missing or invalid token for the AI platform."


def test_llm_answer_is_returned() -> None:
    client, poc = make({RAW: Reply(200, {"choices": [{"message": {"content": "ok"}}]})})
    sign_in(client)
    body = client.post("/api/flow/run", json={"scenario": "llm"}).json()
    assert poc.sent == [("/llm", RAW)]
    assert body["result"]["answer"] == "Model answered: ok" and "server" not in body["tokens"]


def test_apim_unreachable_is_a_502_not_a_crash() -> None:
    client, _ = make({"down": REFUSED})
    assert client.post("/api/flow/run", json={"scenario": "no_token"}).status_code == 502


def test_logout_ends_the_session() -> None:
    client, _ = make({})
    sign_in(client)
    client.post("/auth/logout")
    assert client.get("/api/session").json()["signed_in"] is False


def test_a_sign_in_left_unfinished_expires() -> None:
    now = [0.0]
    client, _ = make({}, clock=lambda: now[0])
    client.get("/auth/login")
    now[0] = 601.0
    assert client.post("/auth/callback", data={"state": "s-1", "code": "c"}).status_code == 400


def test_a_session_expires() -> None:
    now = [0.0]
    client, _ = make({}, clock=lambda: now[0])
    sign_in(client)
    now[0] = 8 * 3600 + 1.0
    assert client.get("/api/session").json()["signed_in"] is False


def test_a_store_keeps_only_the_newest_entries() -> None:
    now = [0.0]
    store = Store(100, clock=lambda: now[0])
    for i in range(MAX_ENTRIES + 5):
        now[0] += 0.001
        store.put(f"k{i}", i)
    assert len(store.items) == MAX_ENTRIES
    assert store.get("k0") is None and store.get(f"k{MAX_ENTRIES + 4}") == MAX_ENTRIES + 4


def test_an_sso_frontend_refused_its_own_token_is_shown_as_a_step_not_a_crash() -> None:
    client, poc = make({})

    def refused(scope: str | None = None) -> str:
        raise RuntimeError("invalid_grant: AADSTS501051: Application is not assigned to a role. Trace ID: 1")

    poc.app_token = refused
    body = client.post("/api/flow/run", json={"scenario": "app_token"}).json()
    assert poc.sent == [], "nothing is sent to APIM without a token"
    assert [s["outcome"] for s in body["steps"]] == ["ok", "fail", "fail"]
    assert "AADSTS501051" in body["result"]["message"] and "Trace ID" not in body["result"]["message"]
