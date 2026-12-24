import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.modules.auth.router import router as auth_router
from app.modules.badges.router import router as badges_router
from app.modules.blog.router import public_router as blog_public_router
from app.modules.blog.router import staff_router as blog_staff_router
from app.modules.buyers.router import router as buyers_router
from app.modules.catalog.router import router as catalog_router
from app.modules.complaints.router import buyer_router as complaints_buyer_router
from app.modules.complaints.router import file_router as complaints_file_router
from app.modules.complaints.router import seller_router as complaints_seller_router
from app.modules.complaints.router import staff_router as complaints_staff_router
from app.modules.criteria.router import router as criteria_router
from app.modules.documents.router import router as documents_router
from app.modules.finance.router import router as finance_router
from app.modules.imagesearch.router import router as image_search_router
from app.modules.measures.router import seller_router as measures_seller_router
from app.modules.measures.router import staff_router as measures_staff_router
from app.modules.orders.router import buyer_router as orders_buyer_router
from app.modules.orders.router import demo_router as orders_demo_router
from app.modules.orders.router import seller_router as orders_seller_router
from app.modules.payments.router import buyer_router as payments_buyer_router
from app.modules.payments.router import demo_router as payments_demo_router
from app.modules.payments.router import gateway_router as payments_gateway_router
from app.modules.payments.router import staff_router as payments_staff_router
from app.modules.products.router import catalog_router as products_catalog_router
from app.modules.products.router import public_router as products_public_router
from app.modules.products.router import seller_router as products_seller_router
from app.modules.products.router import staff_router as products_staff_router
from app.modules.rbac.router import router as rbac_router
from app.modules.refunds.router import buyer_router as refunds_buyer_router
from app.modules.refunds.router import staff_router as refunds_staff_router
from app.modules.reports.router import router as reports_router
from app.modules.reviews.router import buyer_router as reviews_buyer_router
from app.modules.reviews.router import public_router as reviews_public_router
from app.modules.reviews.router import seller_router as reviews_seller_router
from app.modules.sellers.ocr_autofill_router import router as ocr_autofill_router
from app.modules.sellers.router import router as sellers_router
from app.modules.selling.router import router as selling_router
from app.modules.staff.router import router as staff_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler = None
    if get_settings().scheduler_enabled:
        from app.jobs import build_scheduler

        scheduler = build_scheduler()
        scheduler.start()
    yield
    if scheduler is not None:
        scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Sàn TMĐT thực phẩm chay — backend", version="0.8.0 (M7)", lifespan=lifespan)
    install_error_handlers(app)
    # The React frontend runs on another origin. Auth is a Bearer token in the Authorization
    # header, not a cookie, so credentials are not allowed.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for r in (badges_router, auth_router, buyers_router, sellers_router, staff_router, catalog_router, documents_router,
              products_seller_router, products_staff_router, products_public_router, products_catalog_router, image_search_router,
              orders_buyer_router, orders_seller_router, payments_buyer_router, payments_gateway_router,
              reviews_buyer_router, reviews_seller_router, reviews_public_router, complaints_buyer_router, complaints_seller_router,
              complaints_staff_router, complaints_file_router, refunds_buyer_router, refunds_staff_router,
              payments_staff_router, measures_staff_router, measures_seller_router, finance_router, rbac_router, criteria_router,
              selling_router, reports_router, blog_public_router, blog_staff_router, ocr_autofill_router):
        app.include_router(r)
    if settings.demo_mode:  # /demo/* exists only in demo mode (Decisions 2026-12-15 M5a)
        app.include_router(payments_demo_router)
        app.include_router(orders_demo_router)

    @app.get("/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()
