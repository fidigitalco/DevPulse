import asyncio
import re
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.encoders import ENCODERS_BY_TYPE
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api import (
    actions,
    admin,
    analytics,
    applications,
    audience,
    auth,
    billing,
    channels,
    growth,
    ingest,
    integrations,
    links,
    oauth_login,
    push,
    settings,
)
from app.config import get_settings
from app.csrf import IngestCorsMiddleware, OriginCheckMiddleware
from app.db import SessionLocal, engine
from app.migrate import upgrade_database
from app.models import Notification
from app.schemas import iso_timestamp

# Endpoints that return plain dicts are encoded by FastAPI's jsonable_encoder: send their naive
# (server-local) timestamps with the UTC offset too, like the Pydantic models do.
ENCODERS_BY_TYPE[datetime] = iso_timestamp


def _backfill_notification_templates() -> None:
    """Give notifications created before translations existed a template so they can be localised."""
    known = {
        "Welcome to DevPulse": "welcome",
        "Advertising revenue is down": "ads_down",
        "Demo sync completed": "demo_sync",
    }
    with SessionLocal() as db:
        rows = db.scalars(select(Notification).where(Notification.template.is_(None))).all()
        for n in rows:
            if n.title in known:
                n.template = known[n.title]
                if n.template == "demo_sync":
                    m = re.search(r"([\d,]+) duplicates", n.body)
                    n.params = {"dupes": int(m.group(1).replace(",", "")) if m else 0}
            elif m := re.fullmatch(r"(.+) demo enabled", n.title):
                nums = re.findall(r"([\d,]+) (?:new|already)", n.body)
                if len(nums) == 2:
                    n.template = "demo_enabled"
                    n.params = {
                        "provider": m.group(1),
                        "inserted": int(nums[0].replace(",", "")),
                        "dupes": int(nums[1].replace(",", "")),
                    }
        db.commit()


def init_db() -> None:
    upgrade_database(engine)
    _backfill_notification_templates()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    task = None
    if get_settings().scheduler_enabled:
        from app.scheduler import scheduler_loop

        task = asyncio.create_task(scheduler_loop())
    yield
    if task is not None:
        task.cancel()


def create_app() -> FastAPI:
    cfg = get_settings()
    docs = cfg.docs_enabled
    app = FastAPI(
        title="DevPulse API",
        version="0.2.0",
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    # Added first so it runs inside CORS: rejected requests still get CORS headers.
    app.add_middleware(OriginCheckMiddleware, allowed_origins=cfg.cors_origin_list)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-Workspace-Id"],
    )
    app.add_middleware(IngestCorsMiddleware)  # outermost: SDK calls from any origin
    for r in (
        auth.router,
        settings.router,
        applications.router,
        integrations.router,
        analytics.router,
        ingest.router,
        audience.router,
        push.router,
        billing.router,
        admin.router,
        links.router,
        oauth_login.router,
        actions.router,
        growth.router,
        channels.router,
    ):
        app.include_router(r)
    if cfg.static_dir:
        _mount_frontend(app, Path(cfg.static_dir))
    return app


def _mount_frontend(app: FastAPI, root: Path) -> None:
    """Serve the built single-page app; unknown non-API paths fall back to index.html."""
    root = root.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise RuntimeError(f"STATIC_DIR {root} has no index.html; build the frontend first")
    app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/") or path == "api":
            raise HTTPException(status_code=404)
        file = (root / path).resolve()
        if path and file.is_file() and file.is_relative_to(root):
            return FileResponse(file)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = create_app()
