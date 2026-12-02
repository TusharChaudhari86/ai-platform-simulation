"""flow_steps turns one APIM response into the ordered steps the UI animates."""

import pytest

from flow_steps import call_steps, refusal, sign_in_steps, token_view

ECHO = {"aud": "gw", "azp": "platform", "oid": "u1", "scp": "mcp.forward", "roles": None, "groups": ["g-mcp"]}
BEHIND_APIM = {"gateway", "server", "openai"}
FRONT_TOKENS = {"id", "user", "app", "forged", "foreign"}


def ids(steps: list) -> list[str]:
    return [s.id for s in steps]


@pytest.mark.parametrize(
    ("target", "status", "message", "want"),
    [
        ("mcp", 200, "", None),
        ("mcp", 503, "The AI platform is switched off.", "E3"),
        ("mcp", 401, "Missing or invalid token for the AI platform.", "E4"),
        ("mcp", 401, "Jwt is expired", "E10"),
        ("llm", 401, "anything", "E4"),
        ("mcp", 403, "The token does not grant mcp.invoke or MCP.Invoke.All.", "E5"),
        ("mcp", 403, "This caller or MCP server is blocked on the AI platform.", "E6"),
        ("mcp", 403, "You have no access to MCP server echo. Request the access group that grants it.", "E5g"),
        ("llm", 403, "You have no access to model 'gpt-5-mini'.", "E5g"),
        ("llm", 403, "Your account is in too many groups for the token to list them", "E5g"),
        ("mcp", 403, "You are not allowed to reach MCP servers.", "E8"),
        ("mcp", 403, "RBAC: access denied", "E10"),
        ("mcp", 429, "Rate limit is exceeded.", "E7"),
        ("mcp", 502, "Could not obtain a token for mcp-gateway.", "E8"),
        ("mcp", 404, "Resource not found", "E2"),
        ("llm", 404, "DeploymentNotFound", "BACKEND"),
        ("mcp", 503, "upstream connect error", "BACKEND"),
        ("mcp", 400, "bad request", "BACKEND"),
        ("mcp", 500, "boom", "BACKEND"),
        ("llm", 500, "boom", "BACKEND"),
    ],
)
def test_refusal_names_the_step_that_said_no(target: str, status: int, message: str, want: str | None) -> None:
    assert refusal(target, status, message) == want


def test_mcp_as_user_walks_the_whole_diagram() -> None:
    steps = call_steps("mcp", "user", 200, "", ECHO)
    assert ids(steps) == ["E2", "E3", "E4", "E5", "E6", "E5g", "E7", "E8", "E8", "E9", "E10", "MCP", "E11", "E11"]
    assert all(s.outcome == "ok" for s in steps)
    assert steps[-1].path == ("frontend", "user")


def test_the_token_is_swapped_at_apim() -> None:
    steps = call_steps("mcp", "user", 200, "", ECHO)
    to_gateway = next(s for s in steps if s.id == "E9")
    assert to_gateway.tokens == ("server",)
    assert to_gateway.path == ("apim", "gateway")


@pytest.mark.parametrize("credential", ["none", "forged", "foreign"])
def test_a_bad_token_stops_at_apim(credential: str) -> None:
    steps = call_steps("mcp", credential, 401, "Missing or invalid token for the AI platform.", None)
    assert [s.outcome for s in steps if s.id == "E4"] == ["fail"]
    assert steps[-1].path == ("apim", "frontend")
    assert steps[-1].outcome == "fail"
    assert not any(set(s.path) & BEHIND_APIM for s in steps)


def test_a_revoked_access_group_stops_before_the_rate_limit() -> None:
    steps = call_steps("mcp", "user", 403, "You have no access to MCP server echo.", None)
    assert ids(steps) == ["E2", "E3", "E4", "E5", "E6", "E5g", "403"]
    assert steps[-2].outcome == "fail"


def test_an_app_gets_its_own_token_first_and_skips_the_group_check() -> None:
    steps = call_steps("mcp", "app", 200, "", {**ECHO, "scp": None, "roles": ["MCP.Forward.All"], "groups": None})
    assert ids(steps)[:3] == ["E1", "E1", "E2"]
    assert next(s for s in steps if s.id == "E5g").outcome == "skip"
    assert steps[-1].path[-1] == "frontend"


def test_the_model_is_called_with_apims_identity() -> None:
    steps = call_steps("llm", "user", 200, "", None)
    to_model = next(s for s in steps if s.path == ("apim", "openai"))
    assert to_model.tokens == ("model",)
    assert "L1" in ids(steps)


def test_gateway_refusal_travels_back_through_apim() -> None:
    steps = call_steps("mcp", "user", 403, "RBAC: access denied", None)
    assert steps[-2].id == "E10" and steps[-2].outcome == "fail"
    assert steps[-1].path == ("gateway", "apim", "frontend")


def test_backend_down_fails_on_the_way_to_the_gateway() -> None:
    steps = call_steps("mcp", "user", 500, "", None)
    assert steps[-2].path == ("apim", "gateway") and steps[-2].outcome == "fail"


@pytest.mark.parametrize(
    ("target", "credential", "status", "message", "echo"),
    [
        ("mcp", "user", 200, "", ECHO),
        ("mcp", "app", 200, "", ECHO),
        ("llm", "user", 200, "", None),
        ("llm", "app", 200, "", None),
        ("mcp", "forged", 401, "AI platform", None),
        ("mcp", "user", 403, "RBAC: access denied", None),
        ("llm", "user", 500, "", None),
    ],
)
def test_a_front_token_never_travels_past_apim(target: str, credential: str, status: int, message: str, echo: dict | None) -> None:
    for step in call_steps(target, credential, status, message, echo):
        if set(step.path) & BEHIND_APIM:
            assert not set(step.tokens) & FRONT_TOKENS, step


def test_checks_inside_apim_are_marked_inferred() -> None:
    steps = call_steps("mcp", "user", 200, "", ECHO)
    assert next(s for s in steps if s.id == "E2").observed is True
    assert next(s for s in steps if s.id == "E3").observed is False


def test_sign_in_ends_with_both_tokens_at_the_frontend() -> None:
    steps = sign_in_steps()
    assert steps[0].path == ("user", "frontend")
    assert steps[-1].path == ("entra", "frontend")
    assert steps[-1].tokens == ("id", "user")


def test_token_view_keeps_only_the_claims_shown_and_names_groups() -> None:
    view = token_view("User token", {"aud": "api", "appid": "app1", "oid": "u1", "groups": ["g1", "g2"], "secret": "x"}, {"g1": "RES-MCP"})
    assert view["claims"]["azp"] == "app1"
    assert view["claims"]["groups"] == ["RES-MCP", "g2"]
    assert "secret" not in view["claims"]


@pytest.mark.parametrize("credential", ["none", "forged", "foreign"])
def test_a_bad_token_is_always_refused_at_e4_whatever_the_message(credential: str) -> None:
    assert refusal("mcp", 401, "Jwt is missing", credential) == "E4"


def test_an_app_is_refused_by_its_role_never_by_the_skipped_group_check() -> None:
    steps = call_steps("llm", "app", 403, "forbidden", None)
    assert next(s for s in steps if s.id == "E5").outcome == "fail"
    assert not any(s.id == "E5g" for s in steps)


def test_a_failure_behind_apim_is_marked_as_a_guess() -> None:
    steps = call_steps("mcp", "user", 503, "upstream connect error", None)
    assert (steps[-2].outcome, steps[-2].observed) == ("fail", False)
