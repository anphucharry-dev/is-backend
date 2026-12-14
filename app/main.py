import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.modules.auth.router import router as auth_router
from app.modules.buyers.router import router as buyers_router
from app.modules.catalog.router import router as catalog_router
from app.modules.documents.router import router as documents_router
from app.modules.sellers.router import router as sellers_router
from app.modules.staff.router import router as staff_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app() -> FastAPI:
    app = FastAPI(title="Sàn TMĐT thực phẩm chay — backend", version="0.1.0 (M1)")
    install_error_handlers(app)
    # The React frontend runs on another origin. Auth is a Bearer token in the Authorization
    # header, not a cookie, so credentials are not allowed.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for r in (auth_router, buyers_router, sellers_router, staff_router, catalog_router, documents_router):
        app.include_router(r)

    @app.get("/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()
