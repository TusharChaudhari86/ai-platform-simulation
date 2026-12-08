"""Usage tab API with a fake Log Analytics (no Azure)."""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_platform_simulation.api.usage import call_queries, make_router, overview_queries


class FakeRuns:
    def __init__(self, fail: set[str] | None = None) -> None:
        self.queries: list[tuple[str, int]] = []
        self.fail = fail or set()

    async def __call__(self, query: str, minutes: int) -> list[dict[str, Any]]:
        self.queries.append((query, minutes))
        if any(word in query for word in self.fail):
            raise PermissionError("AuthorizationFailed: 403")
        return [{"Metric": "Requests", "Value": 3.0}] if "Metric" in query else [{"Label": "x", "Count": 1}]


def client(runner: Any, clock: Any = None) -> TestClient:
    app = FastAPI()
    app.include_router(make_router(runner, "ws-1", "dev", **({"clock": clock} if clock else {})))
    return TestClient(app)


def test_every_section_reads_only_the_aiplat_functions_for_one_environment() -> None:
    for name, query in overview_queries("dev").items():
        assert "Aiplat" in query, name
        if name != "missing":
            assert "Environment == 'dev'" in query, name
        assert "_CL" not in query, name


def test_usage_returns_each_section() -> None:
    runs = FakeRuns()
    body = client(runs).get("/api/usage?minutes=60").json()
    assert body["configured"] and body["sections"]["tiles"] == [{"Metric": "Requests", "Value": 3.0}]
    assert set(body["sections"]) == set(overview_queries("dev")) and body["errors"] == {}
    assert {minutes for _, minutes in runs.queries} == {60}


def test_a_failing_section_says_why_and_the_rest_still_show() -> None:
    body = client(FakeRuns(fail={"AiplatMcpUsage"})).get("/api/usage").json()
    assert "Log Analytics Reader" in body["errors"]["mcp_tools"] and "tiles" in body["sections"]


def test_results_are_cached_briefly() -> None:
    runs, now = FakeRuns(), [0.0]
    c = client(runs, clock=lambda: now[0])
    c.get("/api/usage?minutes=60")
    first = len(runs.queries)
    c.get("/api/usage?minutes=60")
    assert len(runs.queries) == first
    now[0] = 30.0
    c.get("/api/usage?minutes=60")
    assert len(runs.queries) == 2 * first


def test_unknown_window_is_refused() -> None:
    assert client(FakeRuns()).get("/api/usage?minutes=5").status_code == 422


def test_not_configured_explains_what_to_set() -> None:
    body = client(None).get("/api/usage").json()
    assert not body["configured"] and "LOG_ANALYTICS_WORKSPACE_ID" in body["message"]


def test_one_call_by_correlation_id() -> None:
    runs = FakeRuns()
    body = client(runs).get("/api/usage/call/4c70f104-b552-4591-892e-50a15aafe7a4").json()
    assert set(body["sections"]) == {"edge", "gateway", "evidence"}
    assert all("4c70f104-b552-4591-892e-50a15aafe7a4" in q for q, _ in runs.queries)


@pytest.mark.parametrize("bad", ["x' or 1==1 //", "short", "a" * 65])
def test_correlation_ids_are_validated_before_any_query(bad: str) -> None:
    with pytest.raises(ValueError):
        call_queries(bad)
    runs = FakeRuns()
    assert client(runs).get(f"/api/usage/call/{bad}").status_code in (404, 422) and runs.queries == []


def test_environment_must_be_a_plain_name() -> None:
    with pytest.raises(ValueError):
        make_router(None, "ws", "dev' or 1==1")
