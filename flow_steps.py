"""Turn one call through the platform into the ordered steps the UI animates.

Pure functions, no network. A client sees only the final response (and, for MCP,
what the echo server reports), so every step says whether it was observed or
inferred from that response.

Nodes: user, frontend, entra, apim, gateway, server, openai.
Tokens: code, id, user, app, forged, foreign, identity, server, model.
"""

from dataclasses import dataclass
from typing import Any

SHOWN_CLAIMS = ("aud", "azp", "oid", "scp", "roles", "groups", "exp", "name", "preferred_username")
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


def token_view(label: str, claims: dict[str, Any], group_names: dict[str, str]) -> dict[str, Any]:
    """The claims the UI shows for a token, with access groups named. Never the token itself."""
    shown = {**claims, "azp": claims.get("azp") or claims.get("appid")}
    picked = {k: shown[k] for k in SHOWN_CLAIMS if shown.get(k) is not None}
    if "groups" in picked:
        picked = {**picked, "groups": [group_names.get(g, g) for g in picked["groups"]]}
    return {"label": label, "claims": picked}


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


def call_steps(target: str, credential: str, status: int, message: str, echo: dict[str, Any] | None) -> list[Step]:
    """Steps of one call. target: mcp | llm. credential: user | app | none | forged | foreign."""
    front = FRONT_TOKEN[credential]
    sent = (front,) if front else ()
    refused = refusal(target, status, message, credential)
    steps = [*_before_call(credential),
             Step("E2", "Frontend calls APIM", _sent_text(credential), ("frontend", "apim"), sent)]
    if refused == "E2":
        return [*steps, _back(status, message, ("apim", "frontend"), "APIM publishes no such route.")]
    for check in _apim_checks(target, credential):
        if check.id == refused:
            return [*steps, _failed(check), _back(status, message, ("apim", "frontend"))]
        steps.append(check)
    tail = _mcp_tail(sent, credential, refused, status, message, echo) if target == "mcp" else _llm_tail(refused, status, message)
    if refused is None and credential == "user":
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


def _apim_checks(target: str, credential: str) -> list[Step]:
    """APIM's checks in policy order. Passing ones are inferred: the client only sees the final answer."""
    scope = "mcp.invoke" if target == "mcp" else "llm.invoke"
    role = "MCP.Invoke.All" if target == "mcp" else "LLM.Invoke.All"
    thing = "this MCP server" if target == "mcp" else "this model"
    is_user = credential != "app"
    group = Step("E5g", "Access group (RES)", f"The user's groups claim must hold a group that grants {thing}. APIM reads it from the token, not from Entra.",
                 ("apim",), observed=False)
    if not is_user:
        group = Step("E5g", "Access group (RES)", "Skipped: an app has no groups; its app role already decided.", ("apim",), outcome="skip", observed=False)
    limit = ("Rate limit", "Calls per minute, counted per frontend and user.") if target == "mcp" else ("Token limit", "Model tokens per minute, counted per frontend.")
    return [
        Step("E3", "Kill switch", "The platform team can switch the whole platform off; then every call gets 503.", ("apim",), observed=False),
        Step("E4", "Is the token real and for us?", "Entra's signature, this tenant, and audience (aud) = the platform API.", ("apim",), observed=False),
        Step("E5", "Permission", f"A user token needs scp {scope}; an app token needs roles {role}.", ("apim",), observed=False),
        Step("E6", "Block list", "The platform team can block one frontend by its client ID.", ("apim",), observed=False),
        group,
        Step("E7", *limit, ("apim",), observed=False),
    ]


def _mcp_tail(sent: tuple[str, ...], credential: str, refused: str | None, status: int, message: str, echo: dict[str, Any] | None) -> list[Step]:
    how = ("On-behalf-of: APIM sends the user's token and proves it is APIM with its managed identity, no secret."
           if credential == "user" else "Client credentials as the platform: there is no user to act for.")
    steps = [Step("E8", "APIM asks Entra to swap the token", how, ("apim", "entra"), (*sent, "identity"), observed=False)]
    if refused == "E8":
        return [*steps, Step("E8", "Entra refuses the swap", "No server token, so nothing is forwarded.", ("entra", "apim"), outcome="fail", observed=False),
                _back(status, message, ("apim", "frontend"))]
    about = "still about the same user (oid)" if credential == "user" else "about the platform, with roles MCP.Forward.All"
    steps.append(Step("E8", "Entra issues a server token", f"For mcp-gateway only (new aud), requested by the platform (new azp), {about}. The front token ends here.",
                      ("entra", "apim"), ("server",), observed=echo is not None))
    forward = Step("E9", "APIM forwards to mcp-gateway", "Server token plus x-client-app (which frontend) and x-correlation-id. Headers a caller could fake are dropped.",
                   ("apim", "gateway"), ("server",), observed=echo is not None)
    if refused == "BACKEND":
        return [*steps, _failed(forward, f"Status {status} is not one of APIM's own refusals, so the call most likely failed behind it: "
                                         "mcp-gateway or the MCP server. Is AKS running?", observed=False),
                _back(status, message, ("apim", "frontend"))]
    verify = Step("E10", "mcp-gateway checks the server token", "Signature, audience, the platform as requester, and an access group for this server. Then it removes the token.",
                  ("gateway",), observed=echo is not None)
    if refused == "E10":
        return [*steps, forward, _failed(verify), _back(status, message, ("gateway", "apim", "frontend"))]
    return [
        *steps, forward, verify,
        Step("MCP", "MCP server gets the request", "No token reaches it; it sees only who called (x-token-* headers).", ("gateway", "server"), observed=echo is not None),
        Step("E11", "Response streams back", "Same x-correlation-id all the way, so one call can be traced end to end.", ("server", "gateway", "apim", "frontend")),
    ]


def _llm_tail(refused: str | None, status: int, message: str) -> list[Step]:
    steps = [
        Step("L1", "APIM forces store=false", "No completion is kept on the shared model account, whatever the caller asked.", ("apim",), observed=False),
        Step("L1", "APIM gets a model token", "With its own managed identity. The caller's token is not used past this point.", ("apim", "entra"), ("identity",),
             observed=False),
        Step("L1", "Entra issues the model token", "For Azure OpenAI, about APIM itself.", ("entra", "apim"), ("model",), observed=False),
    ]
    to_model = Step("L1", "APIM calls the model", "Azure OpenAI sees only APIM. The user's token never reaches the model.", ("apim", "openai"), ("model",), observed=False)
    if refused is not None:
        return [*steps, _failed(to_model, f"Status {status} is not one of APIM's own refusals, so the call most likely failed at the model.", observed=False),
                _back(status, message, ("apim", "frontend"))]
    return [
        *steps, to_model,
        Step("L1", "Answer comes back", "APIM also writes an audit record (who, which model, how many tokens) to Event Hubs.", ("openai", "apim", "frontend")),
    ]


def _failed(step: Step, detail: str = "", observed: bool = True) -> Step:
    return Step(step.id, step.title, detail or step.detail, step.path, step.tokens, outcome="fail", observed=observed)


def _back(status: int, message: str, path: tuple[str, ...], why: str = "") -> Step:
    return Step(str(status), f"{status} back to the frontend", why or message or "The call was refused.", path, outcome="fail")
