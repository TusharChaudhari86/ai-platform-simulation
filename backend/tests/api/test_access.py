"""Access API against a fake Microsoft Graph that can lag like the real one."""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_platform_simulation.api.access import AccessService, make_router

GROUPS = {
    "SSO": {"object_id": "g-sso", "display_name": "RES-SSO", "sso_apps": ["poc"]},
    "LLM": {"object_id": "g-llm", "display_name": "RES-LLM", "llm_models": ["gpt-5-mini"]},
    "MCP": {"object_id": "g-mcp", "display_name": "RES-MCP", "mcp_servers": ["echo"]},
}
USER = {"id": "u1", "displayName": "Asha", "mail": "asha@example.org"}


class FakeGa:
    """The parts of grant_access.py the service uses, over an in-memory tenant."""

    class AccessError(Exception):
        pass

    def __init__(self, members: dict[str, set[str]], stale_reads: int = 0, stale_adds: int = 0) -> None:
        self.members = members          # truth: group object_id -> user ids
        self.stale_reads = stale_reads  # memberOf answers with the old state this many times
        self.stale_adds = stale_adds    # add_member wrongly says "already a member" this many times
        self.before = {g: set(u) for g, u in members.items()}
        self.posted: list[tuple[str, Any]] = []
        self.broken = ""                # add_member fails for this group

    def graph_token(self) -> str:
        return "t"

    def make_graph(self, _token: str) -> Any:
        return self._graph

    def _graph(self, method: str, path: str, body: Any) -> tuple[int, dict[str, Any]]:
        if method == "POST":
            self.posted.append((path, body))
            return 201, {}
        if "/memberOf" in path:
            source = self.before if self.stale_reads > 0 else self.members
            self.stale_reads -= 1
            return 200, {"value": [{"id": g} for g, users in source.items() if "u1" in users]}
        if path.startswith("/groups/"):
            group = path.split("/")[2]
            return 200, {"value": [USER] if "u1" in self.members[group] else []}
        return 200, {"value": [USER] if "asha" in path else []}

    def validate_user(self, user: str) -> str:
        if "@" not in user:
            raise self.AccessError(f"'{user}' is not an email address.")
        return user.lower()

    def parse_access(self, keys: str, groups: dict[str, Any]) -> list[str]:
        picked = [k for k in keys.split(",") if k]
        if not picked or any(k not in groups for k in picked):
            raise self.AccessError("Pick at least one of: " + ", ".join(groups))
        return picked

    def user_filter(self, email: str) -> str:
        return f"mail eq '{email}'"

    def graph_error(self, status: int, _body: Any) -> str:
        return str(status)

    def find_user(self, _graph: Any, email: str) -> dict[str, Any]:
        if not email.startswith("asha"):
            raise self.AccessError(f"No user {email} in this tenant. Guests must be invited first.")
        return USER

    def add_member(self, _graph: Any, group: str, user: str) -> str:
        if group == self.broken:
            raise self.AccessError("403 Insufficient privileges")
        if self.stale_adds > 0:
            self.stale_adds -= 1
            return "already a member"
        already = user in self.members[group]
        self.members[group].add(user)
        return "already a member" if already else "added"

    def remove_member(self, _graph: Any, group: str, user: str) -> str:
        was = user in self.members[group]
        self.members[group].discard(user)
        return "removed" if was else "not a member"


def client(ga: FakeGa) -> TestClient:
    app = FastAPI()
    app.include_router(make_router(AccessService(ga, GROUPS, "dev", "https://myapps.microsoft.com", sleep=lambda _s: None)))
    return TestClient(app)


def empty() -> dict[str, set[str]]:
    return {"g-sso": set(), "g-llm": set(), "g-mcp": set()}


def full() -> dict[str, set[str]]:
    return {"g-sso": {"u1"}, "g-llm": {"u1"}, "g-mcp": {"u1"}}


def test_state_lists_columns_sign_in_first_and_users_with_their_groups() -> None:
    body = client(FakeGa({**empty(), "g-sso": {"u1"}, "g-mcp": {"u1"}})).get("/api/access").json()
    assert [c["key"] for c in body["columns"]] == ["SSO", "LLM", "MCP"]
    assert body["columns"][0]["sign_in"] is True and body["columns"][1]["grants"] == "gpt-5-mini"
    assert body["users"] == [{"id": "u1", "name": "Asha", "email": "asha@example.org", "keys": ["SSO", "MCP"]}]


def test_grant_always_includes_sign_in() -> None:
    ga = FakeGa(empty())
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "grant", "keys": ["LLM"]}).json()
    assert ga.members == {"g-sso": {"u1"}, "g-llm": {"u1"}, "g-mcp": set()}
    assert [m["text"] for m in body["messages"]] == ["RES-SSO: added, confirmed", "RES-LLM: added, confirmed"]
    assert body["users"][0]["keys"] == ["LLM", "SSO"]


def test_revoke_removes_only_what_was_picked() -> None:
    ga = FakeGa(full())
    client(ga).post("/api/access", json={"user": "asha@example.org", "action": "revoke", "keys": ["LLM"]})
    assert ga.members == {"g-sso": {"u1"}, "g-llm": set(), "g-mcp": {"u1"}}


def test_revoke_cannot_pick_the_sign_in_group() -> None:
    ga = FakeGa(full())
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "revoke", "keys": ["SSO"]}).json()
    assert body["messages"][0]["kind"] == "err"
    assert ga.members == full()


def test_revoke_all_empties_every_group_and_drops_the_user_from_the_table() -> None:
    ga = FakeGa(full())
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "revoke_all"}).json()
    assert ga.members == empty()
    assert body["users"] == []
    assert not ga.posted, "revoking never deletes or changes the account itself"


def test_a_change_waits_until_entra_confirms_it() -> None:
    ga = FakeGa(empty(), stale_reads=3)
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "grant", "keys": ["MCP"]}).json()
    assert all(m["text"].endswith("confirmed") for m in body["messages"])


def test_a_stale_already_a_member_is_added_again() -> None:
    ga = FakeGa(empty(), stale_adds=2)
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "grant", "keys": ["MCP"]}).json()
    assert ga.members == {"g-sso": {"u1"}, "g-llm": set(), "g-mcp": {"u1"}}
    assert [m["kind"] for m in body["messages"]] == ["ok", "ok"]


def test_a_change_entra_never_shows_is_reported_as_an_error() -> None:
    ga = FakeGa(full(), stale_reads=99)
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "revoke", "keys": ["LLM"]}).json()
    assert body["messages"][0]["kind"] == "err" and "does not show it yet" in body["messages"][0]["text"]


def test_unknown_user_is_an_error_message_not_a_crash() -> None:
    body = client(FakeGa(empty())).post("/api/access", json={"user": "nobody@example.org", "action": "grant", "keys": ["LLM"]}).json()
    assert body["messages"] == [{"kind": "err", "text": "No user nobody@example.org in this tenant. Guests must be invited first."}]


def test_invite_sends_an_invitation_only_to_someone_outside_the_tenant() -> None:
    ga = FakeGa(empty())
    api = client(ga)
    assert api.post("/api/access", json={"user": "asha@example.org", "action": "invite"}).json()["messages"][0]["kind"] == "warn"
    assert not ga.posted
    assert api.post("/api/access", json={"user": "new@example.org", "action": "invite"}).json()["messages"][0]["kind"] == "ok"
    assert ga.posted[0][0] == "/invitations" and ga.posted[0][1]["invitedUserEmailAddress"] == "new@example.org"


@pytest.mark.parametrize("action", ["delete", "deregister", ""])
def test_unknown_actions_are_rejected(action: str) -> None:
    assert client(FakeGa(empty())).post("/api/access", json={"user": "asha@example.org", "action": action}).status_code == 422


def test_one_failing_group_does_not_hide_what_was_changed() -> None:
    ga = FakeGa(empty())
    ga.broken = "g-llm"
    body = client(ga).post("/api/access", json={"user": "asha@example.org", "action": "grant", "keys": ["LLM", "MCP"]}).json()
    assert [(m["kind"], m["text"]) for m in body["messages"]] == [
        ("ok", "RES-SSO: added, confirmed"),
        ("err", "RES-LLM: failed: 403 Insufficient privileges"),
        ("ok", "RES-MCP: added, confirmed"),
    ]
    assert body["users"][0]["keys"] == ["MCP", "SSO"]
