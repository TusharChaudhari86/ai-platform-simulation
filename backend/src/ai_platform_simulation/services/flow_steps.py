"""Turn one call through the platform into the ordered steps the UI animates.

Pure functions, no network. A client sees the final response and mcp-gateway's
x-gov-steps header (what each governance step decided), so every step says
whether it was observed or inferred.

Nodes: user, frontend, entra, apim, gateway, audit, keyvault, server, openai.
Tokens: code, id, user, app, forged, foreign, identity, server, model, key, record.
"""

import base64
import json
from dataclasses import dataclass
from typing import Any

SHOWN_CLAIMS = ("aud", "azp", "oid", "sub", "scp", "roles", "groups", "exp", "name", "preferred_username")
FRONT_TOKEN = {"user": "user", "app": "app", "forged": "forged", "foreign": "foreign", "none": None}


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    detail: str
    path: tuple[str, ...]  # one node: a check inside it; more: travel along these nodes
    tokens: tuple[str, ...] = ()
    outcome: str = "ok"  # ok | fail | skip
    observed: bool = True


def encoded_parts(token: str | None) -> dict[str, Any] | None:
    """The token as sent, minus its signature: header and payload (base64url, as on the wire) and
    the signature's length. Without the signature the text cannot be used to call anything."""
    parts = (token or "").split(".")
    if len(parts) != 3 or not all(parts):
        return None
    return {"header": parts[0], "payload": parts[1], "signature_chars": len(parts[2])}


def token_view(label: str, claims: dict[str, Any], group_names: dict[str, str], token: str | None = None,
               encoded: dict[str, Any] | None = None) -> dict[str, Any]:
    """The claims the UI shows for a token, with access groups named, and its encoded form without the signature."""
    shown = {**claims, "azp": claims.get("azp") or claims.get("appid")}
    picked = {k: shown[k] for k in SHOWN_CLAIMS if shown.get(k) is not None}
    if "groups" in picked:
        picked = {**picked, "groups": [group_names.get(g, g) for g in picked["groups"]]}
    view: dict[str, Any] = {"label": label, "claims": picked}
    encoded = encoded or encoded_parts(token)
    return {**view, "encoded": encoded} if encoded else view


def _payload_claims(encoded: dict[str, Any]) -> dict[str, Any]:
    segment = str(encoded.get("payload", ""))
    try:
        return json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
    except (ValueError, TypeError):
        return {}


def _signatureless(value: Any) -> dict[str, Any] | None:
    """Only a header, a payload and a signature length; anything else from the wire is dropped."""
    if not isinstance(value, dict) or not {"header", "payload", "signature_chars"} <= value.keys():
        return None
    return {"header": str(value["header"]), "payload": str(value["payload"]), "signature_chars": int(value["signature_chars"])}


def platform_tokens(gateway_trace: str | None, apim_assertion: str | None, apim_exchange: str | None,
                    group_names: dict[str, str]) -> dict[str, Any]:
    """Tokens only APIM and mcp-gateway hold, from their DEV token trace headers (never signatures or secrets)."""
    views: dict[str, Any] = {}
    if apim_assertion and apim_assertion.count(".") == 2:
        header, payload, length = apim_assertion.split(".")
        encoded = {"header": header, "payload": payload, "signature_chars": int(length) if length.isdigit() else 0}
        views["identity"] = token_view("APIM identity proof", _payload_claims(encoded), group_names, encoded=encoded)
    elif apim_exchange == "cached":
        views["identity"] = {"label": "APIM identity proof", "claims": {"exchange": "not needed: APIM reused a cached server token"}}
    try:
        trace = json.loads(base64.urlsafe_b64decode((gateway_trace or "") + "=" * (-len(gateway_trace or "") % 4))) if gateway_trace else {}
    except ValueError:
        trace = {}
    for kind, label in (("server_token", "Server token"), ("model_token", "Model token")):
        encoded = _signatureless(trace.get(kind))
        if encoded:
            views[kind.removesuffix("_token")] = token_view(label, _payload_claims(encoded), group_names, encoded=encoded)
    key = trace.get("server_key")
    if isinstance(key, dict):
        views["key"] = {"label": "Server key", "claims": {"chars": key.get("chars"), "sha256": key.get("sha256"), "from": key.get("from")}}
    records = trace.get("records")
    if isinstance(records, list) and records:
        views["record"] = {"label": "Audit records", "claims": {"records": [f"{r.get('phase')} to {r.get('hub') if r.get('to') == 'hub' else 'outbox'}" for r in records]}}
    return views


def refusal(target: str, status: int, message: str, credential: str = "user") -> str | None:
    """Which step refused the call, from the status code and APIM's message; None when it went through.

    BACKEND means: not one of APIM's own refusals, so it failed somewhere behind the checks.
    """
    if status < 400:
        return None
    if status == 401 and credential in ("none", "forged", "foreign"):
        return "E4"  # such a token cannot get past APIM, whatever the message says
    by_text = {
        401: [("", "E4" if target == "llm" or "AI platform" in message else "E10")],
        403: [("blocked", "E6"), ("does not grant", "E5"), ("no access to", "E5g"), ("too many groups", "E5g"),
              ("not allowed to reach MCP", "E8"), ("", "E10" if target == "mcp" else "E5g")],
        404: [("Resource not found", "E2")],
        429: [("", "E7")],
        502: [("", "E8" if target == "mcp" else "BACKEND")],
        503: [("switched off", "E3")],
    }
    step = next((step for text, step in by_text.get(status, []) if text in message), "BACKEND")
    # An app has no groups, so the group check never refuses it: its app role (E5) did.
    return "E5" if step == "E5g" and credential == "app" else step


def app_token_refused_steps(reason: str) -> list[Step]:
    """The frontend asks for a token of its own and Entra says no: an SSO frontend holds no app roles (plan D25)."""
    return [
        Step("E1", "Frontend asks for its own token", "Client credentials: its client ID and secret, no user involved.", ("frontend", "entra")),
        Step("E1", "Entra refuses", "This frontend is an SSO frontend: it may call only on behalf of a signed-in user, so it holds no app roles "
             f"and gets no token of its own. Nothing reaches APIM. Entra said: {reason}", ("entra",), outcome="fail"),
        Step("401", "No token for the frontend", "Background work needs a separately onboarded app that lists exactly the models and MCP servers it may call.",
             ("entra", "frontend"), outcome="fail"),
    ]


def sign_in_steps() -> list[Step]:
    """E1: authorization code flow between the user's browser, the frontend and Entra."""
    return [
        Step("E1", "User opens the frontend", "The frontend has no session yet, so it sends the browser to Microsoft to sign in.", ("user", "frontend")),
        Step("E1", "Frontend asks Entra to sign the user in",
             "It names itself (client ID), where to come back (redirect URI) and what it wants to do for the user: mcp.invoke and llm.invoke.", ("frontend", "entra")),
        Step("E1", "Entra signs the user in",
             "Password and MFA stay between the user and Microsoft. Entra also checks the user is in the SSO access group; without it, sign-in is refused.",
             ("entra",)),
        Step("E1", "A one-time code comes back", "The browser carries a short-lived code to the frontend. The code is not a token and is useless on its own.",
             ("entra", "frontend"), ("code",)),
        Step("E1", "Frontend trades the code for tokens", "Server to server: the code plus the frontend's own secret. Only the real frontend can do this.",
             ("frontend", "entra"), ("code",)),
        Step("E1", "Entra issues two tokens",
             "ID token: who signed in, for the frontend only. User token: for the platform API, with the user's permissions (scp) and access groups (groups).",
             ("entra", "frontend"), ("id", "user")),
    ]


def parse_gov(header: str | None) -> dict[str, str]:
    """mcp-gateway's x-gov-steps header, for example "capture=hub;killswitch=ok;access=user;..."."""
    pairs = [part.split("=", 1) for part in (header or "").split(";") if "=" in part]
    return {k.strip(): v.strip() for k, v in pairs}


def call_steps(target: str, credential: str, status: int, message: str, gov: dict[str, str] | None = None) -> list[Step]:
    """Steps of one call. target: mcp | llm. credential: user | app | none | forged | foreign.

    gov: what mcp-gateway reported in x-gov-steps; present once the call reached it,
    so every gateway step is observed rather than guessed.
    """
    front = FRONT_TOKEN[credential]
    sent = (front,) if front else ()
    refused = None if gov else refusal(target, status, message, credential)
    steps = [*_before_call(credential),
             Step("E2", "Frontend calls APIM", _sent_text(credential), ("frontend", "apim"), sent)]
    if refused == "E2":
        return [*steps, _back(status, message, ("apim", "frontend"), "APIM publishes no such route.")]
    for check in _apim_checks(target, credential, observed=bool(gov)):
        if check.id == refused:
            return [*steps, _failed(check), _back(status, message, ("apim", "frontend"))]
        steps.append(check)
    tail = [*_exchange(target, sent, credential, refused, status, message, bool(gov))]
    if tail[-1].outcome == "fail":
        return [*steps, *tail]
    tail = [*tail, *_governance(target, credential, status, message, gov)]
    if status < 400 and credential == "user":
        tail = [*tail, Step("E11", "Result shown to the user", "The frontend shows the answer. The user never saw a token.", ("frontend", "user"))]
    return [*steps, *tail]


def _before_call(credential: str) -> list[Step]:
    if credential == "app":
        return [
            Step("E1", "Frontend asks for its own token", "Client credentials: its client ID and secret, no user involved. For background work.",
                 ("frontend", "entra")),
            Step("E1", "Entra issues an app token", "For the platform API. Permissions are in roles (what the app itself may do); there is no user and no groups.",
                 ("entra", "frontend"), ("app",)),
        ]
    if credential == "foreign":
        return [
            Step("E1", "Frontend gets a token for another API", "A real Entra token, but for Azure management, not for the platform API.", ("frontend", "entra")),
            Step("E1", "Entra issues it", "Valid signature, wrong audience (aud).", ("entra", "frontend"), ("foreign",)),
        ]
    return []


def _sent_text(credential: str) -> str:
    return {
        "user": "One HTTPS request with the user's token in the Authorization header. This is all the frontend ever sends.",
        "app": "One HTTPS request with the frontend's own token.",
        "none": "A request with no token at all.",
        "forged": "A request with a made-up token: right shape, signed by nobody.",
        "foreign": "A request with a real token that was issued for another API.",
    }[credential]


def _apim_checks(target: str, credential: str, observed: bool) -> list[Step]:
    """APIM's checks in policy order. They passed when the call reached the gateway; otherwise they are inferred."""
    scope = "mcp.invoke" if target == "mcp" else "llm.invoke"
    role = "MCP.Invoke.<server>" if target == "mcp" else "LLM.Invoke.<model>"
    thing = "this MCP server" if target == "mcp" else "this model"
    group = Step("E5g", "Access group (RES)", f"The user's groups claim must hold a group that grants {thing}. APIM reads it from the token, not from Entra.",
                 ("apim",), observed=observed)
    if credential == "app":
        group = Step("E5g", "Access group (RES)", f"Skipped: an app has no groups; its role {role} already decided.", ("apim",), outcome="skip", observed=observed)
    limit = ("Rate limit", "Calls per minute, counted per frontend and user.") if target == "mcp" else ("Token limit", "Model tokens per minute, counted per frontend.")
    return [
        Step("E3", "Kill switch", "The platform team can switch the whole platform off; then every call gets 503.", ("apim",), observed=observed),
        Step("E4", "Is the token real and for us?", "Entra's signature, this tenant, and audience (aud) = the platform API.", ("apim",), observed=observed),
        Step("E5", "Permission", f"A user token needs scp {scope}; an app token needs the role {role} for exactly this one.", ("apim",), observed=observed),
        Step("E6", "Block list", "The platform team can block one frontend by its client ID.", ("apim",), observed=observed),
        group,
        Step("E7", *limit, ("apim",), observed=observed),
    ]


def _exchange(target: str, sent: tuple[str, ...], credential: str, refused: str | None, status: int, message: str, reached: bool) -> list[Step]:
    """E8, E9: APIM swaps the front token for a server token and forwards to mcp-gateway (both paths, plan D26)."""
    how = ("On-behalf-of: APIM sends the user's token and proves it is APIM with its managed identity, no secret. "
           "Entra puts the user's groups as they are right now into the new token."
           if credential == "user" else "Client credentials as the platform: there is no user to act for.")
    steps = [Step("E8", "APIM asks Entra to swap the token", how, ("apim", "entra"), (*sent, "identity"), observed=reached)]
    if refused == "E8":
        return [*steps, Step("E8", "Entra refuses the swap", "No server token, so nothing is forwarded.", ("entra", "apim"), outcome="fail"),
                _back(status, message, ("apim", "frontend"))]
    about = "still about the same user (oid)" if credential == "user" else "about the platform, with roles MCP.Forward.All"
    steps.append(Step("E8", "Entra issues a server token", f"For mcp-gateway only (new aud), requested by the platform (new azp), {about}. The front token ends here.",
                      ("entra", "apim"), ("server",), observed=reached))
    forward = Step("E9", "APIM forwards to mcp-gateway",
                   "Server token plus x-client-app (which frontend) and x-correlation-id. Headers a caller could fake are dropped. "
                   + ("" if target == "mcp" else "LLM calls go through the gateway too, not straight to the model."),
                   ("apim", "gateway"), ("server",), observed=reached)
    if not reached and refused is not None:
        return [*steps, _failed(forward, f"Status {status} did not come from APIM's checks or the gateway: mcp-gateway is not answering. Is AKS running?",
                                observed=False), _back(status, message, ("apim", "frontend"))]
    return [*steps, forward]


GOV_REFUSED = "refused-"


def _governance(target: str, credential: str, status: int, message: str, gov: dict[str, str] | None) -> list[Step]:
    """The gateway's four steps, then the server or model, then the response checks, from x-gov-steps."""
    gov = gov or {}
    upstream_node, label = ("server", "platform-tools") if target == "mcp" else ("openai", "Azure OpenAI")
    capture = gov.get("capture", "")
    where = "the blob outbox, because Event Hubs did not take it" if capture == "outbox" else "Event Hubs"
    who = ("the user's current access groups must grant " + ("this server" if target == "mcp" else "this model")
           if credential == "user" else "an app: APIM already checked its per-server or per-model role; the gateway checks it was named in x-client-app")
    policy = gov.get("policy", "")
    policy_text = {
        "read": "Tool classified as read (the server says readOnlyHint). Arguments checked for secrets and blocked phrases.",
        "write": "Tool classified as write: it changes data (or is not classified, which counts as write). Arguments checked for secrets and blocked phrases.",
    }.get(policy, "Prompt or parameters checked for secrets (keys, tokens, passwords) and blocked phrases such as prompt injection.")
    checks = [
        ("capture", Step("G1", "Request recorded", f"The full request goes to {where} before any check. If it cannot be recorded, the call is refused.",
                         ("gateway", "audit"), ("record",))),
        ("killswitch", Step("G1k", "Gateway kill switch", "Its own switch: whole platform, one MCP server, one model or one app.", ("gateway",))),
        ("access", Step("G2", "Server token and access", f"Verifies the server token itself (signature, audience, issued through the platform). Then {who}.", ("gateway",))),
        ("policy", Step("G3", "Policy", policy_text, ("gateway",))),
    ]
    steps: list[Step] = []
    for key, step in checks:
        value = gov.get(key, "")
        if value.startswith(GOV_REFUSED):
            return [*steps, _failed(step, f"Refused here: {message or step.detail}"), _back(status, message, ("gateway", "apim", "frontend"))]
        steps.append(step)
    if target == "mcp":
        credential_steps = [
            Step("G4", "Server credential from Key Vault", "The gateway reads platform-tools' own key with its workload identity (cached for a few minutes).",
                 ("gateway", "keyvault")),
            Step("G4", "Key Vault returns the key", "The caller's token never goes further than the gateway.", ("keyvault", "gateway"), ("key",)),
        ]
        call = Step("MCP", f"{label} gets the call", "With the gateway's key, plus who called (x-aiplat-user-oid, x-aiplat-client-app). No user token reaches it.",
                    ("gateway", upstream_node), ("key",))
    else:
        credential_steps = [
            Step("G4", "Gateway gets a model token", "With its own workload identity; no key is stored anywhere.", ("gateway", "entra"), ("identity",)),
            Step("G4", "Entra issues the model token", "For Azure OpenAI, about the gateway itself.", ("entra", "gateway"), ("model",)),
        ]
        call = Step("L1", f"{label} gets the call", "store=false is forced, so nothing is kept on the shared account. The user's token never reaches the model.",
                    ("gateway", upstream_node), ("model",))
    if gov.get("credential", "").startswith(GOV_REFUSED):
        return [*steps, _failed(credential_steps[0], f"Refused here: {message}"), _back(status, message, ("gateway", "apim", "frontend"))]
    upstream = gov.get("upstream", "")
    if upstream.startswith(GOV_REFUSED) or (upstream and not upstream.startswith("2")):
        return [*steps, *credential_steps, _failed(call, f"{label} answered {upstream.removeprefix(GOV_REFUSED)}."),
                _back(status, message, (upstream_node, "gateway", "apim", "frontend"))]
    response = gov.get("response", "ok")
    redacted = response.removeprefix("redacted-") if response.startswith("redacted-") else ""
    return [
        *steps, *credential_steps, call,
        Step("G3r", "Response checked", f"{redacted} secret or personal value(s) replaced with [redacted:...] before the caller sees them." if redacted
             else "No secrets or personal data found in the answer.", ("gateway",)),
        Step("G1r", "Response recorded", "What the server really said goes to the audit record in full, with the number of redactions.", ("gateway", "audit"), ("record",)),
        Step("E11", "Answer travels back", "Same x-correlation-id at every hop; x-gov-steps lists what each gateway step decided.",
             (upstream_node, "gateway", "apim", "frontend")),
    ]


def _failed(step: Step, detail: str = "", observed: bool = True) -> Step:
    return Step(step.id, step.title, detail or step.detail, step.path, step.tokens, outcome="fail", observed=observed)


def _back(status: int, message: str, path: tuple[str, ...], why: str = "") -> Step:
    return Step(str(status), f"{status} back to the frontend", why or message or "The call was refused.", path, outcome="fail")
