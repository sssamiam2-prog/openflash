"""FastAPI application factory."""

from __future__ import annotations

import base64
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from openflash import __version__
from openflash.api.deps import init_state
from openflash.api.routes import api_router
from openflash.api.websocket import router as ws_router
from openflash.config import ensure_directories, settings
from openflash.database import db
from openflash.logging_config import setup_logging

STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger("openflash.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    ensure_directories()
    await db.init()
    state = init_state()
    await db.log_event("app_start", {"version": __version__})
    logger.info("OpenFlash %s ready — safety mode read-only", __version__)
    app.state.openflash = state
    yield
    # shutdown
    try:
        await state.connection.disconnect()
    except Exception:
        logger.exception("shutdown disconnect")
    try:
        state.simulator.stop()
        state.lighting.stop()
        state.horn.stop()
        state.vehicle.disarm("App shutdown")
    except Exception:
        pass
    await db.log_event("app_stop", {})
    logger.info("OpenFlash shut down")


def _authorized(request: Request) -> bool:
    expected = (settings.access_password or "").strip()
    if not expected:
        return True
    username = (settings.access_username or "openflash").strip() or "openflash"
    header = request.headers.get("Authorization") or ""
    if not header.startswith("Basic "):
        return False
    try:
        raw = base64.b64decode(header[6:].strip()).decode("utf-8")
        user, _, password = raw.partition(":")
    except Exception:
        return False
    return secrets.compare_digest(user, username) and secrets.compare_digest(password, expected)


def _unauthorized() -> Response:
    return Response(
        content="Authentication required",
        status_code=401,
        headers={"WWW-Authenticate": 'Basic realm="OpenFlash"'},
        media_type="text/plain",
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="OpenFlash",
        description=(
            "Programmable automotive CAN bus research and lighting simulation platform. "
            "Default mode is read-only. Simulated lighting is isolated from live vehicle I/O."
        ),
        version=__version__,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def access_gate(request: Request, call_next):
        if request.url.path == "/healthz":
            return await call_next(request)
        if not _authorized(request):
            return _unauthorized()
        return await call_next(request)

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return JSONResponse({"ok": True})

    app.include_router(api_router)
    app.include_router(ws_router)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def index():
        index_path = STATIC_DIR / "index.html"
        return FileResponse(index_path)

    @app.get("/m")
    async def mobile():
        """Phone / PWA shell for controlling OpenFlash over Wi‑Fi."""
        return FileResponse(STATIC_DIR / "mobile.html")

    @app.get("/manifest.webmanifest")
    async def manifest():
        return FileResponse(
            STATIC_DIR / "manifest.webmanifest",
            media_type="application/manifest+json",
        )

    return app


app = create_app()
