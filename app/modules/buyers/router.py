from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, VALIDATION, error_responses
from app.models import Buyer
from app.modules.auth.deps import current_buyer
from app.modules.buyers import schemas, service

router = APIRouter(prefix="/buyers", tags=["buyers (UC11)"])


@router.post("", status_code=201, response_model=schemas.BuyerOut, responses=error_responses("EMAIL_TAKEN", VALIDATION))
def register(body: schemas.BuyerRegisterIn, session: Session = Depends(get_session, scope="function")):
    return service.register(session, body)


@router.get("/me", response_model=schemas.BuyerOut, responses=error_responses(*AUTH_BUYER))
def me(buyer: Buyer = Depends(current_buyer)):
    return buyer


@router.patch("/me", response_model=schemas.BuyerOut, responses=error_responses(*AUTH_BUYER, VALIDATION))
def update_me(body: schemas.BuyerUpdateIn, buyer: Buyer = Depends(current_buyer), session: Session = Depends(get_session, scope="function")):
    return service.update_profile(session, buyer, body)


@router.post("/me/password", status_code=204, responses=error_responses(*AUTH_BUYER, "WRONG_PASSWORD", VALIDATION))
def change_password(body: schemas.PasswordChangeIn, buyer: Buyer = Depends(current_buyer), session: Session = Depends(get_session, scope="function")):
    service.change_password(session, buyer, body)
    return Response(status_code=204)


@router.get("/me/addresses", response_model=list[schemas.AddressOut], responses=error_responses(*AUTH_BUYER))
def list_addresses(buyer: Buyer = Depends(current_buyer), session: Session = Depends(get_session, scope="function")):
    return service.list_addresses(session, buyer.buyer_id)


@router.post("/me/addresses", status_code=201, response_model=schemas.AddressOut,
             responses=error_responses(*AUTH_BUYER, VALIDATION))
def add_address(body: schemas.AddressIn, buyer: Buyer = Depends(current_buyer), session: Session = Depends(get_session, scope="function")):
    return service.add_address(session, buyer.buyer_id, body)


@router.patch("/me/addresses/{address_id}", response_model=schemas.AddressOut,
              responses=error_responses(*AUTH_BUYER, "ADDRESS_NOT_FOUND", VALIDATION))
def update_address(address_id: int, body: schemas.AddressUpdateIn, buyer: Buyer = Depends(current_buyer),
                   session: Session = Depends(get_session, scope="function")):
    return service.update_address(session, buyer.buyer_id, address_id, body)


@router.delete("/me/addresses/{address_id}", status_code=204,
               responses=error_responses(*AUTH_BUYER, "ADDRESS_NOT_FOUND", "ADDRESS_IN_USE", VALIDATION))
def delete_address(address_id: int, buyer: Buyer = Depends(current_buyer), session: Session = Depends(get_session, scope="function")):
    service.delete_address(session, buyer.buyer_id, address_id)
    return Response(status_code=204)
