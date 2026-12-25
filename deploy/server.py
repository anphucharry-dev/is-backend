"""One address for the whole site: the built React pages at /, the unchanged API under /api.

The API and the pages share the path /blog, so the API gets its own prefix here. Nothing in app/ or frontend/ knows
about this file; it is used by the online copy only (deploy/start.py)."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from app.main import app as api

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


class Pages(StaticFiles):
    """A path that is not a file is a page of the React app, except a missing asset."""

    async def get_response(self, path, scope):
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or Path(path).suffix:
                raise
            path, response = "index.html", await super().get_response("index.html", scope)
        if not Path(path).as_posix().startswith("assets/"):
            response.headers["Cache-Control"] = "no-cache"  # a new version shows at once
        response.headers["X-Robots-Tag"] = "noindex"  # simulated shops must not appear in search engines
        return response


@asynccontextmanager
async def lifespan(_site: FastAPI):
    async with api.router.lifespan_context(api):  # a mounted app does not start its own scheduler
        yield


site = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
site.mount("/api", api)
site.mount("/", Pages(directory=DIST, html=True))
