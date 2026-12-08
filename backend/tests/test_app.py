"""Local-only guards around the API."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.testclient import TestClient

from ai_platform_simulation.app import create_app


def client(tmp_path: Path) -> TestClient:
    router = APIRouter()
    router.add_api_route("/api/thing", lambda: {"ok": True}, methods=["GET", "POST"])
    router.add_api_route("/auth/callback", lambda: {"ok": True}, methods=["POST"])
    (tmp_path / "index.html").write_text("<h1>ui</h1>")
    return TestClient(create_app([router], tmp_path), base_url="http://localhost:8500")


def test_posts_from_this_ui_pass(tmp_path: Path) -> None:
    assert client(tmp_path).post("/api/thing", headers={"origin": "http://localhost:8500"}).status_code == 200


def test_posts_from_another_site_or_without_an_origin_are_refused(tmp_path: Path) -> None:
    api = client(tmp_path)
    assert api.post("/api/thing", headers={"origin": "https://evil.example"}).status_code == 403
    assert api.post("/api/thing").status_code == 403


def test_entra_may_post_the_sign_in_result(tmp_path: Path) -> None:
    assert client(tmp_path).post("/auth/callback", headers={"origin": "https://login.microsoftonline.com"}).status_code == 200


def test_reads_need_no_origin_and_the_ui_is_served(tmp_path: Path) -> None:
    api = client(tmp_path)
    assert api.get("/api/thing").status_code == 200
    assert "<h1>ui</h1>" in api.get("/").text


def test_only_localhost_is_answered(tmp_path: Path) -> None:
    assert client(tmp_path).get("/api/thing", headers={"host": "evil.example:8500"}).status_code == 400


def test_pages_may_load_only_their_own_files(tmp_path: Path) -> None:
    assert client(tmp_path).get("/").headers["content-security-policy"].startswith("default-src 'self'")
