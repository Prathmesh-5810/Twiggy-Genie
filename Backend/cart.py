from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import User
from schemas import AddCartItemRequest, CartResponse, UpdateCartItemRequest
from services import add_cart_item, cart_response, clear_cart_service, delete_cart_item, _get_cart, update_cart_item

router = APIRouter(tags=["cart"])


@router.get("/api/cart", response_model=CartResponse)
def get_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    cart = _get_cart(user, db)
    return cart_response(cart, user, db)


@router.post("/api/cart/items", response_model=CartResponse, status_code=201)
def add_cart_item_route(
    payload: AddCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return add_cart_item(user, db, payload)


@router.put("/api/cart/items/{item_id}", response_model=CartResponse)
def update_cart_item_route(
    item_id: int,
    payload: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return update_cart_item(user, db, item_id, payload)


@router.delete("/api/cart/items/{item_id}", response_model=CartResponse)
def delete_cart_item_route(
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return delete_cart_item(user, db, item_id)


@router.delete("/api/cart", response_model=CartResponse)
def clear_cart_route(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return clear_cart_service(user, db)
