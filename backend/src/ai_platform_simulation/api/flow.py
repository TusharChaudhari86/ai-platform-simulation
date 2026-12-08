"""Flow tab API: SSO sign-in for the frontend, then real calls through APIM, returned as steps.

Tokens stay in this process. The browser gets a session cookie and decoded claims, never a token.
One process, one machine: sessions live in memory and end when the server stops.
"""

import os
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict
from typing import Any, Literal

import requests
from fastapi import APIRouter, Cookie, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from ai_platform_simulation.services.flow_steps import (
    app_token_refused_steps,
    call_steps,
    parse_gov,
    platform_tokens,
    sign_in_steps,
    token_view,
)

# The internal MCP server behind the governance gateway (plan D26).
MCP_PATH = os.environ.get("UI_MCP_PATH", "/ai/mcp/platform-tools/mcp")
MCP_HEADERS = {"accept": "application/json, text/event-stream"}


def _tool(name: str, **arguments: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}


def _chat(text: str) -> dict[str, Any]:
    return {"model": os.environ.get("MODEL", "gpt-5-mini"), "messages": [{"role": "user", "content": text}], "max_completion_tokens": 200}


# id: (title, target, credential, request body)
SCENARIOS: dict[str, tuple[str, str | None, str, dict[str, Any] | None]] = {
    "sign_in": ("Sign in (SSO)", None, "user", None),
    "mcp": ("MCP: search runbooks (read)", "mcp", "user", _tool("search_runbooks", query="vpn")),
    "mcp_write": ("MCP: open a ticket (write)", "mcp", "user", _tool("create_ticket", title="VPN is down for my team")),
    "llm": ("Ask the model", "llm", "user", _chat("Reply with exactly: ok")),
    "llm_secret": ("Password in the prompt", "llm", "user", _chat("Remember this, password: Winter2026!")),
    "no_token": ("No token", "mcp", "none", _tool("search_runbooks", query="vpn")),
    "forged_token": ("Forged token", "mcp", "forged", _tool("search_runbooks", query="vpn")),
    "wrong_audience": ("Token for another API", "mcp", "foreign", _tool("search_runbooks", query="vpn")),
    "app_token": ("Frontend's own token (no user)", "mcp", "app", _tool("search_runbooks", query="vpn")),
}
FOREIGN_SCOPE = "https://management.azure.com/.default"
COOKIE = "sid"
PENDING_SECONDS = 600  # a sign-in must finish within this time
SESSION_SECONDS = 8 * 3600
MAX_ENTRIES = 50  # per store: this is a one-person tool


class Run(BaseModel):
    scenario: Literal["sign_in", "mcp", "mcp_write", "llm", "llm_secret", "no_token", "forged_token", "wrong_audience", "app_token"]


def error_text(response: requests.Response) -> str:
    """The platform's own error message, without the rest of the body (APIM's, or the gateway's JSON-RPC error)."""
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    if not isinstance(body, dict):
        return ""
    error = body.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or "")[:300]
    return str(error or body.get("message") or "")[:300]


class Store:
    """A small in-memory store whose entries expire, oldest dropped first when full."""

    def __init__(self, seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.seconds, self.clock = seconds, clock
        self.items: dict[str, tuple[float, Any]] = {}

    def put(self, key: str, value: Any) -> None:
        now = self.clock()
        fresh = {k: v for k, v in self.items.items() if now - v[0] < self.seconds}
        kept = dict(sorted(fresh.items(), key=lambda item: item[1][0])[-(MAX_ENTRIES - 1):])
        self.items = {**kept, key: (now, value)}

    def get(self, key: str | None) -> Any:
        created, value = self.items.get(key or "", (0.0, None))
        return value if value is not None and self.clock() - created < self.seconds else None

    def pop(self, key: str | None) -> Any:
        value = self.get(key)
        self.items = {k: v for k, v in self.items.items() if k != key}
        return value


def make_router(poc: Any, group_names: dict[str, str], redirect_uri: str, clock: Callable[[], float] = time.monotonic) -> APIRouter:
    """poc: the frontend's config and helpers (clients/entra.py). group_names: access group ID to display name."""
    router = APIRouter()
    sessions = Store(SESSION_SECONDS, clock)
    pending = Store(PENDING_SECONDS, clock)   # sign-ins in progress, by OAuth state
    failures = Store(PENDING_SECONDS, clock)  # why a sign-in was refused, by a one-time ID

    def view(label: str, claims: dict[str, Any], token: str | None = None) -> dict[str, Any]:
        return token_view(label, claims, group_names, token)

    def signed_in(sid: str | None) -> dict[str, Any] | None:
        return sessions.get(sid)

    def session_tokens(session: dict[str, Any]) -> dict[str, Any]:
        return {"id": view("ID token", session["id_claims"], session.get("id_token")),
                "user": view("User token", poc.claims(session["access_token"]), session["access_token"])}

    def credential_for(kind: str, session: dict[str, Any] | None) -> tuple[str | None, dict[str, Any]]:
        """The token to send for this scenario, and what the UI may show of it."""
        if kind == "user" and session:
            return session["access_token"], {"user": session_tokens(session)["user"]}
        if kind == "app":
            token = poc.app_token()
            return token, {"app": view("App token", poc.claims(token), token)}
        if kind == "foreign":
            token = poc.app_token(FOREIGN_SCOPE)
            return token, {"foreign": view("Token for another API", poc.claims(token), token)}
        if kind == "forged":
            return poc.FORGED, {"forged": view("Forged token", poc.claims(poc.FORGED), poc.FORGED)}
        return None, {}

    @router.get("/auth/login")
    def login() -> RedirectResponse:
        flow = poc.frontend.initiate_auth_code_flow(poc.USER_SCOPES, redirect_uri=redirect_uri, response_mode="form_post")
        pending.put(flow["state"], flow)
        return RedirectResponse(flow["auth_uri"])

    @router.post("/auth/callback")
    async def callback(request: Request) -> RedirectResponse:
        # Entra posts here from the user's browser; the OAuth state (checked by MSAL) ties it to a sign-in we started.
        form = {k: str(v) for k, v in (await request.form()).items()}
        flow = pending.pop(form.get("state"))
        if flow is None:
            raise HTTPException(400, "Unknown or repeated sign-in; start again.")
        try:
            result = await run_in_threadpool(poc.frontend.acquire_token_by_auth_code_flow, flow, form)
        except ValueError as error:
            result = {"error_description": str(error)}
        if "access_token" not in result:
            # The reason stays here; the URL carries only a one-time ID, so no other site can put text on our page.
            failure = secrets.token_urlsafe(16)
            failures.put(failure, str(result.get("error_description") or result.get("error") or "Sign-in failed").splitlines()[0][:300])
            return RedirectResponse(f"/?tab=flow&auth_error={failure}", 303)
        sid = secrets.token_urlsafe(32)
        sessions.put(sid, {"id_claims": result.get("id_token_claims") or {}, "id_token": result.get("id_token"), "access_token": result["access_token"]})
        response = RedirectResponse("/?tab=flow&signed_in=1", 303)
        response.set_cookie(COOKIE, sid, httponly=True, samesite="lax")
        return response

    @router.post("/auth/logout")
    def logout(sid: str | None = Cookie(default=None)) -> dict[str, bool]:
        sessions.pop(sid)
        return {"signed_in": False}

    @router.get("/api/session")
    def session_state(auth_error: str | None = None, sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        session = signed_in(sid)
        scenarios = [{"id": k, "title": title, "needs_user": credential == "user"} for k, (title, _target, credential, _body) in SCENARIOS.items()]
        common = {"scenarios": scenarios, "auth_error": failures.pop(auth_error) or ""}
        if not session:
            return {"signed_in": False, **common}
        claims = session["id_claims"]
        return {"signed_in": True, **common, "name": claims.get("name") or "", "username": claims.get("preferred_username") or "",
                "expires_at": poc.claims(session["access_token"]).get("exp")}

    @router.post("/api/flow/run")
    def run(request: Run, sid: str | None = Cookie(default=None)) -> dict[str, Any]:
        title, target, credential, body = SCENARIOS[request.scenario]
        session = signed_in(sid)
        if credential == "user" and not session:
            raise HTTPException(401, "Sign in first.")
        if target is None:
            return {"scenario": request.scenario, "title": title, "steps": [asdict(s) for s in sign_in_steps()],
                    "tokens": session_tokens(session), "result": None}
        try:
            token, tokens = credential_for(credential, session)
        except RuntimeError as error:  # Entra refused the token (MSAL's error text, never a secret)
            reason = str(error).split(" Trace ID")[0][:240]
            return {"scenario": request.scenario, "title": title, "tokens": {}, "steps": [asdict(s) for s in app_token_refused_steps(reason)],
                    "result": {"status": 401, "ok": False, "message": f"Entra refused the token: {reason}", "ms": 0, "correlation_id": None,
                               "answer": "", "sent_headers": None}}
        path, headers = (MCP_PATH, MCP_HEADERS) if target == "mcp" else (poc.LLM, {})
        started = time.monotonic()
        try:
            response = poc.call(path, token, body, headers=headers)
        except requests.RequestException as error:
            raise HTTPException(502, f"APIM did not answer: {type(error).__name__}") from error
        elapsed = round((time.monotonic() - started) * 1000)
        message = "" if response.ok else error_text(response)
        gov = parse_gov(response.headers.get("x-gov-steps"))
        tokens = {**tokens, **platform_tokens(response.headers.get("x-gov-token-trace"), response.headers.get("x-gov-apim-assertion"),
                                              response.headers.get("x-gov-apim-exchange"), group_names)}
        return {
            "scenario": request.scenario, "title": title, "tokens": tokens,
            "steps": [asdict(s) for s in call_steps(target, credential, response.status_code, message, gov or None)],
            "result": {"status": response.status_code, "ok": response.ok, "message": message, "ms": elapsed,
                       "correlation_id": response.headers.get("x-correlation-id"), "answer": _answer(target, response),
                       "gov_steps": response.headers.get("x-gov-steps")},
        }

    return router


def _answer(target: str, response: requests.Response) -> str:
    if not response.ok:
        return ""
    if target == "llm":
        try:
            return "Model answered: " + str(response.json()["choices"][0]["message"]["content"])[:300]
        except (ValueError, KeyError, IndexError, TypeError):
            return ""
    try:
        content = response.json()["result"]["content"]
        return "Tool answered: " + " ".join(str(c.get("text", "")) for c in content)[:300]
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""
