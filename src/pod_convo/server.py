"""The local web server: serves the prebuilt web app and the API."""

import secrets
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from pod_convo import settings
from pod_convo.events import EventBus
from pod_convo.library import Library, card
from pod_convo.youtube import Refused, YouTube, video_id

STATIC_DIR = Path(__file__).parent / "static"
COOKIE = "pod_convo_token"
LONG_SECONDS = 6 * 3600  # longer than this: ask before adding


class NewEpisode(BaseModel):
    link: str
    long_ok: bool = False  # the user already said "Add anyway" to a long Episode


def create_app(
    token: str,
    port: int,
    settings_dir: Path = settings.DEFAULT_DIR,
    youtube: YouTube | None = None,
) -> FastAPI:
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

    youtube = youtube or YouTube()
    adding = threading.Lock()  # one add at a time, so the same link never makes two folders

    def library() -> Library:
        return Library(settings.episode_folder(settings_dir))

    @app.get("/api/episodes")
    def list_episodes() -> dict:
        return {"episodes": [card(episode) for _, episode in library().episodes()]}

    @app.post("/api/episodes")
    def add_episode(new: NewEpisode) -> JSONResponse:
        try:
            id = video_id(new.link)
            found = library().find(id)
            if found:
                return JSONResponse({"episode": card(found[1]), "already": True})
            meta = youtube.metadata(id)
        except Refused as refusal:
            return JSONResponse({"refused": str(refusal)}, status_code=422)
        seconds = meta.get("duration") or 0
        if seconds > LONG_SECONDS and not new.long_ok:
            question = f"This is {round(seconds / 3600)} h long and will take a while. Add anyway?"
            return JSONResponse({"confirm": question}, status_code=409)
        thumbnail = youtube.thumbnail(meta)
        with adding:
            found = library().find(id)
            if found:
                return JSONResponse({"episode": card(found[1]), "already": True})
            episode = library().add(meta, thumbnail)
        return JSONResponse({"episode": card(episode)}, status_code=201)

    @app.get("/api/episodes/{id}")
    def get_episode(id: str) -> dict:
        found = library().find(id)
        if not found:
            raise HTTPException(404, "No such Episode")
        return {"episode": card(found[1])}

    @app.get("/api/episodes/{id}/thumbnail.jpg")
    def thumbnail(id: str) -> FileResponse:
        found = library().find(id)
        if not found or not (found[0] / "thumbnail.jpg").is_file():
            raise HTTPException(404, "No thumbnail")
        return FileResponse(found[0] / "thumbnail.jpg", media_type="image/jpeg")

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="web")
    return app
