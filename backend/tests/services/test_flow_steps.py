"""flow_steps turns one call into the ordered steps the UI animates, using mcp-gateway's x-gov-steps."""

import pytest

from ai_platform_simulation.services.flow_steps import call_steps, parse_gov, refusal, sign_in_steps, token_view

OK_MCP = parse_gov("capture=hub;killswitch=ok;access=user;policy=read;credential=keyvault;upstream=200;response=redacted-2")
OK_LLM = parse_gov("capture=hub;killswitch=ok;access=user;policy=ok;credential=workload-identity;upstream=200;response=ok")
FRONT_TOKENS = {"id", "user", "app", "forged", "foreign"}
BEHIND_APIM = {"gateway", "server", "openai", "keyvault", "audit"}


def ids(steps: list) -> list[str]:
    return [s.id for s in steps]


def test_parse_gov() -> None:
    assert parse_gov("capture=hub;policy=refused-403") == {"capture": "hub", "policy": "refused-403"}
    assert parse_gov(None) == {} and parse_gov("") == {}


@pytest.mark.parametrize(
    ("target", "status", "message", "want"),
    [
        ("mcp", 200, "", None),
        ("mcp", 503, "The AI platform is switched off.", "E3"),
        ("mcp", 401, "Missing or invalid token for the AI platform.", "E4"),
        ("mcp", 403, "The token does not grant mcp.invoke or MCP.Invoke.platform-tools.", "E5"),
        ("mcp", 403, "This caller or MCP server is blocked on the AI platform.", "E6"),
        ("mcp", 403, "You have no access to MCP server platform-tools.", "E5g"),
        ("mcp", 403, "You are not allowed to reach MCP servers.", "E8"),
        ("mcp", 429, "Rate limit is exceeded.", "E7"),
        ("mcp", 502, "Could not obtain a token for mcp-gateway.", "E8"),
        ("mcp", 500, "boom", "BACKEND"),
    ],
)
def test_without_gateway_steps_apims_message_names_the_step(target: str, status: int, message: str, want: str | None) -> None:
    assert refusal(target, status, message) == want


def test_an_mcp_call_walks_apim_the_gateway_steps_and_the_server() -> None:
    steps = call_steps("mcp", "user", 200, "", OK_MCP)
    assert ids(steps) == ["E2", "E3", "E4", "E5", "E6", "E5g", "E7", "E8", "E8", "E9",
                          "G1", "G1k", "G2", "G3", "G4", "G4", "MCP", "G3r", "G1r", "E11", "E11"]
    assert all(s.outcome == "ok" and s.observed for s in steps)
    assert steps[-1].path == ("frontend", "user")


def test_the_gateway_reads_the_key_from_key_vault_and_records_to_event_hubs() -> None:
    steps = call_steps("mcp", "user", 200, "", OK_MCP)
    assert next(s for s in steps if s.id == "G1").path == ("gateway", "audit")
    assert next(s for s in steps if s.tokens == ("key",) and s.path == ("keyvault", "gateway"))
    assert next(s for s in steps if s.id == "MCP").path == ("gateway", "server")
    assert "2 secret or personal" in next(s for s in steps if s.id == "G3r").detail


def test_llm_goes_through_the_gateway_and_its_identity() -> None:
    steps = call_steps("llm", "user", 200, "", OK_LLM)
    assert next(s for s in steps if s.id == "E9").path == ("apim", "gateway")
    assert next(s for s in steps if s.id == "L1").path == ("gateway", "openai")
    assert ("gateway", "entra") in [s.path for s in steps if s.id == "G4"]


def test_a_policy_refusal_stops_at_the_gateways_policy_step() -> None:
    gov = parse_gov("capture=hub;killswitch=ok;access=user;policy=refused-403")
    steps = call_steps("llm", "user", 403, "Refused: the request contains a secret (password).", gov)
    assert ids(steps)[-2:] == ["G3", "403"] and steps[-2].outcome == "fail"
    assert steps[-1].path == ("gateway", "apim", "frontend")
    assert not any(s.path[-1] in ("openai", "keyvault") for s in steps)


def test_the_gateway_kill_switch_refuses_after_recording() -> None:
    gov = parse_gov("capture=hub;killswitch=refused-503")
    steps = call_steps("mcp", "user", 503, "This MCP server is switched off on the AI platform.", gov)
    assert ids(steps)[-3:] == ["G1", "G1k", "503"]


def test_a_revoked_user_stopped_by_the_gateway() -> None:
    gov = parse_gov("capture=hub;killswitch=ok;access=refused-403")
    steps = call_steps("mcp", "user", 403, "You have no access to MCP server platform-tools.", gov)
    assert steps[-2].id == "G2" and steps[-2].outcome == "fail"


def test_an_upstream_error_fails_at_the_server() -> None:
    gov = parse_gov("capture=hub;killswitch=ok;access=user;policy=read;credential=keyvault;upstream=500;response=ok")
    steps = call_steps("mcp", "user", 500, "", gov)
    assert steps[-2].id == "MCP" and steps[-2].outcome == "fail"


def test_a_gateway_that_does_not_answer() -> None:
    steps = call_steps("mcp", "user", 500, "boom", None)
    assert steps[-2].id == "E9" and steps[-2].outcome == "fail" and not steps[-2].observed


@pytest.mark.parametrize("credential", ["none", "forged", "foreign"])
def test_a_bad_token_stops_at_apim(credential: str) -> None:
    steps = call_steps("mcp", credential, 401, "Missing or invalid token for the AI platform.", None)
    assert [s.outcome for s in steps if s.id == "E4"] == ["fail"]
    assert not any(set(s.path) & BEHIND_APIM for s in steps)


def test_apim_checks_are_observed_once_the_gateway_answered_and_inferred_otherwise() -> None:
    assert next(s for s in call_steps("mcp", "user", 200, "", OK_MCP) if s.id == "E3").observed
    refused = call_steps("mcp", "user", 403, "You have no access to MCP server platform-tools.", None)
    assert not next(s for s in refused if s.id == "E3").observed


def test_an_app_skips_apims_group_check() -> None:
    steps = call_steps("mcp", "app", 200, "", {**OK_MCP, "access": "app"})
    assert next(s for s in steps if s.id == "E5g").outcome == "skip"
    assert ids(steps)[:3] == ["E1", "E1", "E2"]


@pytest.mark.parametrize(("target", "gov"), [("mcp", OK_MCP), ("llm", OK_LLM)])
def test_a_front_token_never_travels_past_apim(target: str, gov: dict) -> None:
    for credential in ("user", "app"):
        for step in call_steps(target, credential, 200, "", gov):
            if set(step.path) & BEHIND_APIM:
                assert not set(step.tokens) & FRONT_TOKENS, step


def test_sign_in_ends_with_both_tokens_at_the_frontend() -> None:
    steps = sign_in_steps()
    assert steps[-1].path == ("entra", "frontend") and steps[-1].tokens == ("id", "user")


def test_token_view_keeps_only_the_claims_shown_and_names_groups() -> None:
    view = token_view("User token", {"aud": "api", "appid": "app1", "groups": ["g1", "g2"], "secret": "x"}, {"g1": "RES-MCP"})
    assert view["claims"]["azp"] == "app1" and view["claims"]["groups"] == ["RES-MCP", "g2"] and "secret" not in view["claims"]


def test_encoded_parts_drop_the_signature_and_ignore_non_jwts() -> None:
    from ai_platform_simulation.services.flow_steps import encoded_parts
    assert encoded_parts("aaa.bbb.SECRET") == {"header": "aaa", "payload": "bbb", "signature_chars": 6}
    assert encoded_parts("not-a-jwt") is None and encoded_parts(None) is None and encoded_parts("a..c") is None


def _b64(value: dict) -> str:
    import base64
    import json
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


def test_platform_tokens_from_the_trace_headers() -> None:
    from ai_platform_simulation.services.flow_steps import platform_tokens
    server = {"header": "h", "payload": _b64({"aud": "gw", "groups": ["g1"]}), "signature_chars": 342}
    trace = _b64({"server_token": server, "model_token": {**server, "payload": _b64({"aud": "https://cognitiveservices.azure.com"})},
                  "server_key": {"chars": 64, "sha256": "abc123def456", "from": "Key Vault secret k"},
                  "records": [{"phase": "request", "to": "hub", "hub": "evh-mcp"}, {"phase": "response", "to": "outbox", "hub": "evh-mcp"}]})
    views = platform_tokens(trace, f"ah.{_b64({'aud': 'fb60', 'sub': 'apim'})}.342", "new", {"g1": "RES-MCP"})
    assert views["server"]["claims"] == {"aud": "gw", "groups": ["RES-MCP"]} and views["server"]["encoded"]["signature_chars"] == 342
    assert views["model"]["claims"]["aud"] == "https://cognitiveservices.azure.com"
    assert views["identity"]["claims"]["sub"] == "apim"
    assert views["key"]["claims"] == {"chars": 64, "sha256": "abc123def456", "from": "Key Vault secret k"}
    assert views["record"]["claims"]["records"] == ["request to evh-mcp", "response to outbox"]


def test_platform_tokens_drop_anything_but_header_payload_and_length() -> None:
    from ai_platform_simulation.services.flow_steps import platform_tokens
    trace = _b64({"server_token": {"header": "h", "payload": "p", "signature_chars": 3, "signature": "LEAK"}})
    assert "LEAK" not in str(platform_tokens(trace, None, None, {}))
    assert platform_tokens(None, None, "cached", {})["identity"]["claims"]["exchange"].startswith("not needed")
    assert platform_tokens("not-base64!!", None, None, {}) == {}
