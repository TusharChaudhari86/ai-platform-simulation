"""The web app around the API routers: local-only guards and the built UI."""

from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

# Entra posts the sign-in result here from its own origin; the OAuth state protects it instead.
CROSS_SITE_POSTS = {"/auth/callback"}
CONTENT_SECURITY_POLICY = "default-src 'self'; frame-ancestors 'none'"


def create_app(routers: list[APIRouter], ui_dir: Path) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def same_origin_posts(request: Request, call_next):  # type: ignore[no-untyped-def]
        # Only this UI may change anything: blocks other sites from acting through your browser.
        if request.method not in ("GET", "HEAD") and request.url.path not in CROSS_SITE_POSTS:
            if request.headers.get("origin") != f"http://{request.headers.get('host')}":
                return JSONResponse({"detail": "Cross-site request refused"}, status_code=403)
        response: Response = await call_next(request)
        # The UI needs only its own files; nothing injected into a page could load or send anything elsewhere.
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        return response

    # Answer only as localhost, so another site's name cannot be pointed at this server.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    for router in routers:
        app.include_router(router)
    if ui_dir.is_dir():
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app
