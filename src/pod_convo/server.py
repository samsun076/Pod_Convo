"""The local web server: serves the prebuilt web app and the API."""

import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pod_convo.events import EventBus

STATIC_DIR = Path(__file__).parent / "static"
COOKIE = "pod_convo_token"


def create_app(token: str, port: int) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    own_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    own_origins = {f"http://{host}" for host in own_hosts}

    def refused() -> PlainTextResponse:
        return PlainTextResponse("Refused. Open Pod_Convo from its launcher.", status_code=403)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.headers.get("host") not in own_hosts:
            return refused()
        origin = request.headers.get("origin")
        if origin is not None and origin not in own_origins:
            return refused()
        if request.url.path == "/open":
            given = request.query_params.get("token", "")
            if not secrets.compare_digest(given, token):
                return refused()
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(COOKIE, token, httponly=True, samesite="strict")
            return response
        if not secrets.compare_digest(request.cookies.get(COOKIE, ""), token):
            return refused()
        return await call_next(request)

    app.state.events = EventBus()

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        return StreamingResponse(
            app.state.events.stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="web")
    return app
