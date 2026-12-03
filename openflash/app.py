"""FastAPI application factory."""

from __future__ import annotations

import hashlib
import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from openflash import __version__
from openflash.api.deps import init_state
from openflash.api.routes import api_router
from openflash.api.websocket import router as ws_router
from openflash.config import ensure_directories, settings
from openflash.database import db
from openflash.logging_config import setup_logging
from openflash.services import public_access

STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger("openflash.app")
ACCESS_COOKIE = "openflash_access"


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    ensure_directories()
    if settings.public_base_url:
        try:
            public_access.set_public_base_url(settings.public_base_url)
            logger.info("Public base URL from env: %s", public_access.get_public_base_url())
        except ValueError as exc:
            logger.warning("Ignoring invalid OPENFLASH_PUBLIC_BASE_URL: %s", exc)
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


def _password_enabled() -> bool:
    return bool((settings.access_password or "").strip())


def _access_token() -> str:
    raw = f"openflash-access:{settings.access_password}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _authorized(request: Request) -> bool:
    if not _password_enabled():
        return True
    cookie = request.cookies.get(ACCESS_COOKIE) or ""
    return secrets.compare_digest(cookie, _access_token())


def _login_page(error: str = "", next_path: str = "/") -> str:
    err = f'<p class="err">{error}</p>' if error else ""
    nxt = quote(next_path or "/", safe="/?=&")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>OpenFlash — Enter password</title>
  <style>
    :root {{ color-scheme: dark; }}
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center;
      font-family: "Segoe UI", system-ui, sans-serif;
      background: radial-gradient(1200px 600px at 20% 0%, #243246, #0f1620 55%);
      color: #e8eef7;
    }}
    form {{
      width: min(360px, 92vw); padding: 1.4rem 1.35rem 1.5rem;
      border: 1px solid #334155; border-radius: 14px; background: #152033cc;
      box-shadow: 0 18px 50px rgba(0,0,0,.35);
    }}
    h1 {{ margin: 0 0 .35rem; font-size: 1.35rem; letter-spacing: .02em; }}
    p {{ margin: 0 0 1rem; color: #9fb0c5; font-size: .92rem; }}
    label {{ display: block; font-size: .8rem; color: #b7c6d6; margin-bottom: .35rem; }}
    input {{
      width: 100%; box-sizing: border-box; border-radius: 10px; border: 1px solid #405066;
      background: #0f1724; color: #fff; padding: .7rem .8rem; font-size: 1rem;
    }}
    button {{
      margin-top: .9rem; width: 100%; border: 0; border-radius: 10px; padding: .75rem;
      background: #3b82f6; color: white; font-weight: 650; font-size: .95rem; cursor: pointer;
    }}
    button:hover {{ background: #2563eb; }}
    .err {{ color: #ff8e8e; margin: 0 0 .8rem; }}
  </style>
</head>
<body>
  <form method="post" action="/login">
    <h1>OpenFlash</h1>
    <p>Enter the access password to continue.</p>
    {err}
    <input type="hidden" name="next" value="{nxt}" />
    <label for="password">Password</label>
    <input id="password" name="password" type="password" autocomplete="current-password" autofocus required />
    <button type="submit">Unlock</button>
  </form>
</body>
</html>"""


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
        path = request.url.path
        if path in {"/healthz", "/login"} or path.startswith("/login?"):
            return await call_next(request)
        if _authorized(request):
            return await call_next(request)

        # Browser pages → password form; API/WS callers → 401 JSON
        accept = (request.headers.get("accept") or "").lower()
        wants_html = "text/html" in accept or path in {"/", "/m"} or path.endswith(".html")
        if wants_html and request.method in {"GET", "HEAD"}:
            nxt = path
            if request.url.query:
                nxt = f"{path}?{request.url.query}"
            return RedirectResponse(url=f"/login?next={quote(nxt, safe='/?=&')}", status_code=303)
        return JSONResponse({"detail": "Authentication required"}, status_code=401)

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return JSONResponse({"ok": True})

    @app.get("/login", include_in_schema=False)
    async def login_get(request: Request, next: str = "/"):
        if _authorized(request):
            return RedirectResponse(next or "/", status_code=303)
        return HTMLResponse(_login_page(next_path=next or "/"))

    @app.post("/login", include_in_schema=False)
    async def login_post(
        password: str = Form(...),
        next: str = Form("/"),
    ):
        expected = (settings.access_password or "").strip()
        if expected and secrets.compare_digest(password, expected):
            dest = next if next.startswith("/") else "/"
            resp = RedirectResponse(url=dest, status_code=303)
            resp.set_cookie(
                ACCESS_COOKIE,
                _access_token(),
                httponly=True,
                samesite="lax",
                max_age=60 * 60 * 24 * 30,
                path="/",
            )
            return resp
        return HTMLResponse(_login_page(error="Wrong password.", next_path=next or "/"), status_code=401)

    @app.post("/logout", include_in_schema=False)
    async def logout():
        resp = RedirectResponse(url="/login", status_code=303)
        resp.delete_cookie(ACCESS_COOKIE, path="/")
        return resp

    # Allow GitHub Pages / phone browsers to call a tunnelled API when configured.
    cors_list = [o.strip() for o in (settings.cors_origins or "").split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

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
