"""Access tab API: who is in which RES access group; grant, revoke, invite (D24).

Stand-in for the access request process, like grant_access.py, whose logic it reuses.
Membership changes are confirmed against Entra before they are reported, because
Microsoft Graph reads lag about 10 s behind writes.
"""

import time
import urllib.parse
from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel

OUTCOME = {"added": "ok", "already a member": "ok", "removed": "warn", "not a member": "warn"}
FAILED = "failed: "
Message = dict[str, str]


class Change(BaseModel):
    user: str
    action: Literal["grant", "revoke", "revoke_all", "invite"]
    keys: list[str] = []


def grants(group: dict[str, Any]) -> str:
    """What a group grants, as a short list: 'gpt-5-mini', 'echo', 'ai-platform-poc'."""
    return ", ".join(item for key in ("llm_models", "mcp_servers", "sso_apps") for item in group.get(key) or [])


class AccessService:
    """Reads and changes access group membership through grant_access.py (ga)."""

    def __init__(self, ga: Any, groups: dict[str, Any], env: str, invite_redirect: str, sleep: Callable[[float], None] = time.sleep) -> None:
        self.ga, self.groups, self.env, self.invite_redirect, self.sleep = ga, groups, env, invite_redirect, sleep
        # Users reach LLM and MCP only through an SSO frontend, so sign-in groups come with every grant.
        self.sign_in = sorted(k for k, g in groups.items() if g.get("sso_apps"))
        self.access = sorted(k for k in groups if k not in self.sign_in)
        self.columns = self.sign_in + self.access

    def graph(self) -> Any:
        return self.ga.make_graph(self.ga.graph_token())

    def state(self, graph: Any, messages: list[Message], changed: tuple[dict[str, Any], str, set[str]] | None = None) -> dict[str, Any]:
        users, errors = self._users(graph)
        if changed:  # group listings lag behind memberOf; show the user just changed as Entra confirmed them
            person, email, keys = changed
            users = {k: v for k, v in users.items() if k != person["id"]}
            if keys:
                users[person["id"]] = {"id": person["id"], "name": person.get("displayName") or "", "email": email, "keys": sorted(keys)}
        return {
            "env": self.env,
            "columns": [{"key": k, "display_name": self.groups[k]["display_name"], "grants": grants(self.groups[k]), "sign_in": k in self.sign_in}
                        for k in self.columns],
            "users": sorted(users.values(), key=lambda u: u["name"].lower()),
            "messages": messages + [{"kind": "err", "text": text} for text in errors],
        }

    def change(self, request: Change) -> dict[str, Any]:
        graph = self.graph()
        try:
            email = self.ga.validate_user(request.user)
            if request.action == "invite":
                return self.state(graph, [self._invite(graph, email)])
            if request.action == "revoke_all":
                chosen = list(self.columns)
            else:
                picked = self.ga.parse_access(",".join(request.keys), {k: self.groups[k] for k in self.access})
                chosen = self.sign_in + picked if request.action == "grant" else picked
            person = self.ga.find_user(graph, email)
            messages, have = self._apply(graph, person["id"], chosen, grant=request.action == "grant")
        except self.ga.AccessError as error:
            return self.state(graph, [{"kind": "err", "text": str(error)}])
        return self.state(graph, messages, (person, email, have))

    def _users(self, graph: Any) -> tuple[dict[str, dict[str, Any]], list[str]]:
        """Every member of any access group, with the group keys they hold; plus lookup errors."""
        users: dict[str, dict[str, Any]] = {}
        errors = []
        for key in self.columns:
            status, body = graph("GET", f"/groups/{self.groups[key]['object_id']}/members?$select=id,displayName,userPrincipalName,mail,otherMails&$top=999", None)
            if status != 200:
                errors.append(f"{self.groups[key]['display_name']}: {self.ga.graph_error(status, body)}")
                continue
            for m in body.get("value", []):
                email = m.get("mail") or next(iter(m.get("otherMails") or []), None) or m.get("userPrincipalName") or ""
                known = users.get(m["id"], {"id": m["id"], "name": m.get("displayName") or "", "email": email, "keys": []})
                users[m["id"]] = {**known, "keys": [*known["keys"], key]}
        return users, errors

    def _invite(self, graph: Any, email: str) -> Message:
        """Invite an external user as a guest (Graph sends the email); skip anyone already in the tenant."""
        query = urllib.parse.urlencode({"$filter": self.ga.user_filter(email), "$select": "id", "$count": "true"})
        status, body = graph("GET", f"/users?{query}", None)
        if status != 200:
            raise self.ga.AccessError(f"Looking up {email} failed: {self.ga.graph_error(status, body)}")
        if body.get("value"):
            return {"kind": "warn", "text": f"{email} is already in the tenant; grant access directly."}
        invitation = {"invitedUserEmailAddress": email, "inviteRedirectUrl": self.invite_redirect, "sendInvitationMessage": True}
        status, body = graph("POST", "/invitations", invitation)
        if status != 201:
            raise self.ga.AccessError(f"Inviting {email} failed: {self.ga.graph_error(status, body)}")
        return {"kind": "ok", "text": f"Invitation sent to {email}. You can grant access now; it works once they accept."}

    def _memberships(self, graph: Any, user_id: str) -> set[str]:
        """Access group keys the user is in, as Entra reports them now."""
        status, body = graph("GET", f"/users/{user_id}/memberOf?$select=id&$top=999", None)
        if status != 200:
            raise self.ga.AccessError(f"Reading memberships failed: {self.ga.graph_error(status, body)}")
        ids = {x["id"] for x in body.get("value", [])}
        return {k for k, g in self.groups.items() if g["object_id"] in ids}

    def _settle(self, graph: Any, user_id: str, keys: list[str], grant: bool, tries: int = 15) -> tuple[set[str], set[str]]:
        """Wait until Entra shows the change; returns (keys not yet in the wanted state, memberships)."""
        pending: set[str] = set()
        have: set[str] = set()
        for attempt in range(tries):
            have = self._memberships(graph, user_id)
            pending = {k for k in keys if (k in have) != grant}
            if not pending:
                break
            if attempt < tries - 1:
                self.sleep(2)
        return pending, have

    def _apply(self, graph: Any, user_id: str, keys: list[str], grant: bool) -> tuple[list[Message], set[str]]:
        """Add or remove, then confirm against Entra. A stale 'already a member' right after a removal is retried."""
        change = self.ga.add_member if grant else self.ga.remove_member
        outcomes = {k: self._attempt(change, graph, k, user_id) for k in keys}
        done = [k for k in keys if k not in self._failed(outcomes)]
        pending, have = self._settle(graph, user_id, done, grant)
        if grant and pending:
            outcomes = {**outcomes, **{k: self._attempt(self.ga.add_member, graph, k, user_id) for k in pending}}
            pending, have = self._settle(graph, user_id, sorted(pending - self._failed(outcomes)), grant)
        failed = self._failed(outcomes)
        messages = [
            {"kind": "err", "text": f"{self.groups[k]['display_name']}: {outcomes[k]}"} if k in failed
            else {"kind": "err", "text": f"{self.groups[k]['display_name']}: {outcomes[k]}, but Entra does not show it yet; reload in a minute"} if k in pending
            else {"kind": OUTCOME.get(outcomes[k], "ok"), "text": f"{self.groups[k]['display_name']}: {outcomes[k]}, confirmed"}
            for k in keys
        ]
        return messages, have

    def _attempt(self, change: Callable[..., str], graph: Any, key: str, user_id: str) -> str:
        """One membership change; a failure becomes that group's outcome, so the other groups are still reported."""
        try:
            return change(graph, self.groups[key]["object_id"], user_id)
        except self.ga.AccessError as error:
            return f"{FAILED}{error}"

    @staticmethod
    def _failed(outcomes: dict[str, str]) -> set[str]:
        return {k for k, outcome in outcomes.items() if outcome.startswith(FAILED)}


def make_router(service: AccessService) -> APIRouter:
    router = APIRouter(prefix="/api/access")

    @router.get("")
    def read() -> dict[str, Any]:
        return service.state(service.graph(), [])

    @router.post("")
    def change(request: Change) -> dict[str, Any]:
        return service.change(request)

    return router
