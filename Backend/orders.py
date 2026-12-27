from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import User
from schemas import OrderOut, OrderPlaceRequest, OrderPreviewRequest, OrderPreviewResponse
from services import cancel_order_service, get_order_service, list_orders_service, place_order_service, preview_order_service

router = APIRouter(tags=["orders"])


@router.post("/api/orders/preview", response_model=OrderPreviewResponse)
def preview_order(
    payload: OrderPreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    return preview_order_service(user, db, payload)


@router.post("/api/orders/place")
def place_order(
    payload: OrderPlaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    return place_order_service(user, db, payload)


@router.get("/api/orders", response_model=list[OrderOut])
def list_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderOut]:
    return list_orders_service(user, db)


@router.get("/api/orders/{order_id}", response_model=OrderOut)
def get_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    return get_order_service(user, db, order_id)


@router.post("/api/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    return cancel_order_service(user, db, order_id)
