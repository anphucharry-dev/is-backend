"""UC01 seller endpoints. Sign-up and new rounds are multipart: a JSON field `data` plus the
document files; each document names its file by `file_index`."""

import json
from typing import TypeVar

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_SELLER, VALIDATION, error_responses
from app.models import Seller
from app.modules.auth.deps import current_seller
from app.modules.sellers import schemas, service
from app.shared.storage import read_uploads

router = APIRouter(prefix="/sellers", tags=["sellers (UC01)"])

M = TypeVar("M", bound=BaseModel)

# Errors of one application round with its documents and files (register and resubmit).
_ROUND_ERRORS = ("UNKNOWN_DOCUMENT_TYPE", "WRONG_DOCUMENT_KIND", "EXPIRY_REQUIRED", "EXPIRY_BEFORE_ISSUE", "BAD_FILE_INDEX",
                 "UNKNOWN_CATEGORY", "BAD_FILE_TYPE", "BAD_FILE_SIZE", VALIDATION)


def _parse(model: type[M], raw: str) -> M:
    try:
        return model.model_validate(json.loads(raw))
    except json.JSONDecodeError as exc:
        raise RequestValidationError([{"loc": ("data",), "msg": "data must be JSON", "type": "json_invalid"}]) from exc
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


@router.post("/register", status_code=201, response_model=schemas.SubmissionOut,
             responses=error_responses("EMAIL_TAKEN", "SHOP_NAME_TAKEN", "ACCOUNT_TAKEN", *_ROUND_ERRORS))
def register(data: str = Form(...), files: list[UploadFile] | None = File(None), session: Session = Depends(get_session, scope="function")):
    body = _parse(schemas.SellerRegisterIn, data)
    uploads = read_uploads(files)
    return service.register(session, body, uploads)


@router.get("/me", response_model=schemas.SellerMeOut, responses=error_responses(*AUTH_SELLER))
def me(seller: Seller = Depends(current_seller), session: Session = Depends(get_session, scope="function")):
    return service.me(session, seller)


@router.get("/me/applications", response_model=list[schemas.ApplicationOut], responses=error_responses(*AUTH_SELLER))
def my_rounds(seller: Seller = Depends(current_seller), session: Session = Depends(get_session, scope="function")):
    return service.list_rounds(session, seller.seller_id)


@router.post("/me/applications", status_code=201, response_model=schemas.SubmissionOut,
             responses=error_responses(*AUTH_SELLER, *_ROUND_ERRORS))
def submit_round(data: str = Form(...), files: list[UploadFile] | None = File(None),
                       seller: Seller = Depends(current_seller), session: Session = Depends(get_session, scope="function")):
    body = _parse(schemas.RoundSubmitIn, data)
    uploads = read_uploads(files)
    return service.submit_round(session, seller.seller_id, body.application, body.documents, uploads)


@router.get("/me/documents", response_model=list[schemas.DocumentOut], responses=error_responses(*AUTH_SELLER))
def my_documents(seller: Seller = Depends(current_seller), session: Session = Depends(get_session, scope="function")):
    return service.documents_out(session, seller.seller_id)
