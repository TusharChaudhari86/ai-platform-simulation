"""Frontend config and helpers for entra_apim_poc.ipynb. Every value comes from backend/.env.

The frontend is a confidential web app: it signs users in through Entra ID
(authorization code, SSO) and calls APIM with the user's token. It can also call
with its own app token (client credentials) for work without a user.
"""

import base64
import json
import os
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

import msal
import requests
from dotenv import load_dotenv

from ai_platform_simulation.config import ENV_FILE

load_dotenv(ENV_FILE, override=True)
_blank = [k for k in ["TENANT_ID", "CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI", "API_URI", "APIM_URL"] if not os.environ.get(k)]
if _blank:
    raise RuntimeError(f"Set {', '.join(_blank)} in backend/.env, then restart the kernel")

TENANT_ID = os.environ["TENANT_ID"]
CLIENT_ID = os.environ["CLIENT_ID"]
REDIRECT_URI = os.environ["REDIRECT_URI"]
API_URI = os.environ["API_URI"]
APIM_URL = os.environ["APIM_URL"]
MCP = os.environ["MCP_PATH"]
LLM = os.environ["LLM_PATH"]
MODEL = os.environ["MODEL"]
MCP_LIMIT = int(os.environ["MCP_CALLS_PER_MINUTE"])
RUN_LIMIT_TESTS = os.environ.get("RUN_LIMIT_TESTS", "false").lower() == "true"

USER_SCOPES = [f"{API_URI}/mcp.invoke", f"{API_URI}/llm.invoke"]  # delegated, on behalf of the user
APP_SCOPE = f"{API_URI}/.default"                                  # the frontend's own app roles

frontend = msal.ConfidentialClientApplication(
    CLIENT_ID, client_credential=os.environ["CLIENT_SECRET"],
    authority=f"https://login.microsoftonline.com/{TENANT_ID}")

MCP_BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
LLM_BODY = {"model": MODEL, "messages": [{"role": "user", "content": "Reply with exactly: ok"}], "max_completion_tokens": 200}
FORGED = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJhdWQiOiJ4In0.c2lnbmF0dXJl"  # JWT-shaped, signed by nobody

# What each refusal means, in diagram order.
REFUSALS = {401: "E4 token rejected", 403: "E5/E6 no permission, blocked, or no access group; E8 exchange refused",
            429: "E7 rate limit", 502: "E8 Entra unreachable", 503: "E3 kill switch on"}


# --- Entra ID ---------------------------------------------------------------------
def _token(result: dict) -> dict:
    if "access_token" not in result:
        raise RuntimeError(f"{result.get('error')}: {result.get('error_description')}")
    return result


def sso_sign_in() -> dict:
    """User signs in through the browser (authorization code flow); returns MSAL's result with both tokens."""
    flow = frontend.initiate_auth_code_flow(USER_SCOPES, redirect_uri=REDIRECT_URI, response_mode="form_post")
    reply: dict = {}

    class Callback(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            reply.update({k: v[0] for k, v in parse_qs(body).items()})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Signed in. You can close this tab.")

        def log_message(self, *args: Any) -> None:
            pass

    with HTTPServer(("localhost", urlparse(REDIRECT_URI).port), Callback) as server:
        webbrowser.open(flow["auth_uri"])
        while "code" not in reply and "error" not in reply:
            server.handle_request()
    return _token(frontend.acquire_token_by_auth_code_flow(flow, reply))


def app_token(scope: str = APP_SCOPE) -> str:
    """The frontend's own token (client credentials), no user."""
    return _token(frontend.acquire_token_for_client([scope]))["access_token"]


def claims(token: str) -> dict:
    p = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))


MEANING = {"aud": "who the token is for", "azp": "app that asked for it", "oid": "who it is about",
           "scp": "what the app may do for the user", "roles": "what the caller itself may do",
           "groups": "access groups (RES) of the user", "exp": "expires at"}


def explain(token: str) -> None:
    """Print the claims that matter here, one per line, with what each means."""
    c = claims(token)
    for k, meaning in MEANING.items():
        v = c.get(k)
        if k == "exp" and v:
            v = time.strftime("%H:%M:%S", time.localtime(v))
        print(f"  {k:<7} {meaning:<34} {v}")


# --- APIM ---------------------------------------------------------------------------
def call(path: str, token: str | None = None, body: dict | None = None, method: str = "POST",
         headers: dict | None = None) -> requests.Response:
    h = {**({"Authorization": f"Bearer {token}"} if token else {}), **(headers or {})}
    return requests.request(method, f"{APIM_URL}{path}", json=body, headers=h, timeout=60)


def seen(r: requests.Response) -> dict:
    """What the MCP server (echo stand-in) says it received; x-token-* describe the server token Envoy verified."""
    h = r.json()["request"]["headers"]
    roles, groups = h.get("x-token-roles"), h.get("x-token-groups")
    return {"aud": h.get("x-token-aud"), "azp": h.get("x-token-azp"), "oid": h.get("x-token-oid"),
            "scp": h.get("x-token-scp"), "roles": json.loads(base64.b64decode(roles)) if roles else None,
            "groups": json.loads(base64.b64decode(groups)) if groups else None,
            "client_app": h.get("x-client-app"), "correlation_id": h.get("x-correlation-id"),
            "token_reached_server": "authorization" in h, "spoofed_header_reached": "x-aiplat-caller-id" in h}


# --- checks -------------------------------------------------------------------------
def check(label: str, got: Any, want: Any) -> None:
    print(f"{'ok  ' if got == want else 'FAIL'} {label}: expected {want!r}, got {got!r}")


def status(label: str, r: requests.Response, want: int) -> None:
    check(label, r.status_code, want)
    print("      ", REFUSALS.get(r.status_code, ""), "|", r.text[:200].replace("\n", " "))


def until(fn: Callable[[], Any], want: Any, tries: int = 14, wait: int = 5) -> Any:
    got = None
    for _ in range(tries):
        got = fn()
        if got == want:
            break
        time.sleep(wait)
    return got
