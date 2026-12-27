from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from clock import get_clock
from database import get_db
from deps import get_current_user
from eta import compute_eta, is_open_now
from models import Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem, Restaurant, User
from schemas import (
    AddCartItemRequest,
    CartResponse,
    OrderOut,
    OrderItemOut,
    OrderPlaceRequest,
    OrderPreviewRequest,
    OrderPreviewResponse,
    UpdateCartItemRequest,
    CartItemOut,
)


def _dish_allowed(user: User, dish: Dish, restaurant: Restaurant) -> bool:
    if user.diet == "veg" and dish.veg_type != "veg":
        return False
    if user.diet == "jain" and not (dish.veg_type == "veg" and dish.jain_friendly):
        return False
    if user.diet == "eggetarian" and dish.veg_type not in ("veg", "egg"):
        return False
    if set(user.allergens or []) & set(dish.allergens or []):
        return False
    if not is_open_now(restaurant.open_hours, restaurant.is_open, get_clock()):
        return False
    return True


def _get_cart(user: User, db: Session) -> Cart | None:
    return db.scalar(select(Cart).where(Cart.user_id == user.id))


def cart_response(cart: Cart | None, user: User, db: Session) -> CartResponse:
    if cart is None:
        return CartResponse(user_id=user.id, budget=user.default_budget)
    items_out = []
    subtotal = 0
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        rest = db.get(Restaurant, dish.restaurant_id) if dish else None
        allowed = bool(dish and rest and _dish_allowed(user, dish, rest))
        price = dish.price if dish else 0
        item_sub = price * ci.quantity
        subtotal += item_sub
        items_out.append(
            CartItemOut(
                id=ci.id,
                dish_id=ci.dish_id,
                dish_name=dish.name if dish else "",
                restaurant_id=dish.restaurant_id if dish else "",
                price=price,
                quantity=ci.quantity,
                subtotal=item_sub,
                allowed=allowed,
            )
        )
    restaurant_name = None
    if cart.restaurant_id:
        r = db.get(Restaurant, cart.restaurant_id)
        restaurant_name = r.name if r else None
    over_budget = subtotal > (user.default_budget or 0)
    return CartResponse(
        id=cart.id,
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=restaurant_name,
        items=items_out,
        subtotal=subtotal,
        total=subtotal,
        budget=user.default_budget,
        over_budget=over_budget,
    )


def add_cart_item(user: User, db: Session, payload: AddCartItemRequest) -> CartResponse:
    dish = db.get(Dish, payload.dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    if not _dish_allowed(user, dish, restaurant):
        raise HTTPException(status_code=400, detail="Item not allowed by diet/allergen/open rules")

    cart = _get_cart(user, db)
    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=None)
        db.add(cart)
        db.commit()
        db.refresh(cart)

    if cart.restaurant_id is not None and cart.restaurant_id != dish.restaurant_id:
        raise HTTPException(status_code=400, detail="Cart already contains items from another restaurant")

    existing_qty = 0
    dish_in_cart = False
    for ci in cart.items:
        if ci.dish_id == dish.id:
            existing_qty = ci.quantity
            dish_in_cart = True
    new_qty = existing_qty + payload.quantity
    proposed = 0
    for ci in cart.items:
        d = db.get(Dish, ci.dish_id)
        q = new_qty if ci.dish_id == dish.id else ci.quantity
        proposed += (d.price if d else 0) * q
    if not dish_in_cart:
        proposed += dish.price * payload.quantity
    if proposed > (user.default_budget or 0):
        raise HTTPException(status_code=400, detail="Exceeds budget")

    found = False
    for ci in cart.items:
        if ci.dish_id == dish.id:
            ci.quantity = new_qty
            found = True
    if not found:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=payload.quantity))
    if cart.restaurant_id is None:
        cart.restaurant_id = dish.restaurant_id
    db.commit()
    db.refresh(cart)
    return cart_response(cart, user, db)


def update_cart_item(user: User, db: Session, item_id: int, payload: UpdateCartItemRequest) -> CartResponse:
    cart = _get_cart(user, db)
    if cart is None:
        raise HTTPException(status_code=404, detail="Cart not found")
    ci = db.get(CartItem, item_id)
    if ci is None or ci.cart_id != cart.id:
        raise HTTPException(status_code=404, detail="Item not found")
    dish = db.get(Dish, ci.dish_id)
    restaurant = db.get(Restaurant, dish.restaurant_id) if dish else None

    if payload.quantity == 0:
        db.delete(ci)
        db.commit()
        db.refresh(cart)
        if not cart.items:
            cart.restaurant_id = None
            db.commit()
            db.refresh(cart)
        return cart_response(cart, user, db)

    old_qty = ci.quantity
    if payload.quantity < old_qty:
        ci.quantity = payload.quantity
        db.commit()
        db.refresh(cart)
        return cart_response(cart, user, db)

    if not _dish_allowed(user, dish, restaurant):
        raise HTTPException(status_code=400, detail="Item not allowed")
    proposed = 0
    for c in cart.items:
        d = db.get(Dish, c.dish_id)
        q = payload.quantity if c.id == ci.id else c.quantity
        proposed += (d.price if d else 0) * q
    if proposed > (user.default_budget or 0):
        raise HTTPException(status_code=400, detail="Exceeds budget")
    ci.quantity = payload.quantity
    db.commit()
    db.refresh(cart)
    return cart_response(cart, user, db)


def delete_cart_item(user: User, db: Session, item_id: int) -> CartResponse:
    cart = _get_cart(user, db)
    if cart is None:
        raise HTTPException(status_code=404, detail="Cart not found")
    ci = db.get(CartItem, item_id)
    if ci is None or ci.cart_id != cart.id:
        raise HTTPException(status_code=404, detail="Item not found")
    db.delete(ci)
    db.commit()
    db.refresh(cart)
    if not cart.items:
        cart.restaurant_id = None
        db.commit()
        db.refresh(cart)
    return cart_response(cart, user, db)


def clear_cart_service(user: User, db: Session) -> CartResponse:
    cart = _get_cart(user, db)
    if cart is None:
        return CartResponse(user_id=user.id, budget=user.default_budget)
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    db.commit()
    db.refresh(cart)
    return cart_response(cart, user, db)


def _cart_hash(cart: Cart, user: User, db: Session, address: str) -> str:
    import hashlib
    import json
    items = []
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        items.append({"dish_id": ci.dish_id, "qty": ci.quantity, "price": dish.price if dish else 0})
    items.sort(key=lambda x: x["dish_id"])
    total = sum(i["price"] * i["qty"] for i in items)
    payload = {"items": items, "total": total, "address": address, "restaurant_id": cart.restaurant_id}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _recheck_cart(cart: Cart, user: User, db: Session, address: str) -> tuple[int, int | None]:
    if cart is None or not cart.items:
        raise HTTPException(status_code=400, detail="Cart is empty")
    rest_ids = {db.get(Dish, ci.dish_id).restaurant_id for ci in cart.items}
    if len(rest_ids) > 1:
        raise HTTPException(status_code=400, detail="Multiple restaurants in cart")
    rid = cart.restaurant_id or next(iter(rest_ids))
    restaurant = db.get(Restaurant, rid)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    if not is_open_now(restaurant.open_hours, restaurant.is_open, get_clock()):
        raise HTTPException(status_code=400, detail="Restaurant closed")
    total = 0
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if dish is None:
            raise HTTPException(status_code=404, detail="Dish not found")
        if dish.restaurant_id != rid:
            raise HTTPException(status_code=400, detail="Restaurant mismatch")
        if not _dish_allowed(user, dish, restaurant):
            raise HTTPException(status_code=400, detail="Item not allowed")
        total += dish.price * ci.quantity
    if total > (user.default_budget or 0):
        raise HTTPException(status_code=400, detail="Exceeds budget")
    min_prep = min(db.get(Dish, ci.dish_id).prep_minutes for ci in cart.items)
    user_lat, user_lng = user.lat, user.lng
    eta = compute_eta(min_prep, restaurant.lat, restaurant.lng, user_lat, user_lng)
    return total, eta["eta_minutes"]


def preview_order_service(user: User, db: Session, payload: OrderPreviewRequest) -> OrderPreviewResponse:
    cart = _get_cart(user, db)
    address = payload.address if payload.address is not None else (user.address or "")
    total, eta_minutes = _recheck_cart(cart, user, db, address)
    if total > 2000 and not payload.high_value_confirmed:
        raise HTTPException(status_code=400, detail="High value confirmation required")
    now = get_clock()
    expires = (now + timedelta(minutes=5)).replace(tzinfo=None)
    ch = _cart_hash(cart, user, db, address)
    conf = OrderConfirmation(
        user_id=user.id,
        expires_at=expires,
        used=False,
        total_amount=total,
        address=address,
        cart_hash=ch,
        high_value_confirmed=payload.high_value_confirmed,
    )
    db.add(conf)
    db.commit()
    db.refresh(conf)
    return OrderPreviewResponse(
        confirmation_id=conf.id,
        total=total,
        eta_minutes=eta_minutes,
        expires_at=expires,
    )


def place_order_service(user: User, db: Session, payload: OrderPlaceRequest) -> OrderOut:
    conf = db.get(OrderConfirmation, payload.confirmation_id)
    if conf is None or conf.user_id != user.id:
        raise HTTPException(status_code=404, detail="Confirmation not found")

    # Conditional mark-used FIRST (atomic). Handles "already used" and
    # "expired" via the WHERE clause; a losing request gets 409 here,
    # before anything else is read or checked.
    now = get_clock().replace(tzinfo=None)
    result = db.execute(
        update(OrderConfirmation)
        .where(OrderConfirmation.id == conf.id, OrderConfirmation.used == False, OrderConfirmation.expires_at >= now)
        .values(used=True)
    )
    if result.rowcount == 0:
        # Determine why the update failed: already used (409) or expired (400).
        conf = db.get(OrderConfirmation, conf.id)
        if conf is not None and conf.used:
            raise HTTPException(status_code=409, detail="Confirmation already used or expired")
        if conf is not None and conf.expires_at < now:
            raise HTTPException(status_code=400, detail="Confirmation expired")
        raise HTTPException(status_code=409, detail="Confirmation already used or expired")

    cart = _get_cart(user, db)
    address = conf.address
    try:
        total, _ = _recheck_cart(cart, user, db, address)
        if conf.cart_hash != _cart_hash(cart, user, db, address):
            raise HTTPException(status_code=400, detail="Cart changed")
        if total != float(conf.total_amount):
            raise HTTPException(status_code=400, detail="Total changed")
        if conf.address != address:
            raise HTTPException(status_code=400, detail="Address changed")
        if total > 2000 and not (conf.high_value_confirmed or payload.high_value_confirmed):
            raise HTTPException(status_code=400, detail="High value confirmation required")
    except HTTPException:
        db.rollback()
        db.execute(update(OrderConfirmation).where(OrderConfirmation.id == conf.id).values(used=False))
        db.commit()
        raise

    order = Order(user_id=user.id, status="PLACED", total_amount=total, address=address)
    db.add(order)
    db.flush()
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        db.add(OrderItem(order_id=order.id, dish_id=dish.id, dish_name=dish.name, quantity=ci.quantity, unit_price=dish.price))
    db.execute(update(OrderConfirmation).where(OrderConfirmation.id == conf.id).values(order_id=order.id))
    for ci in list(cart.items):
        db.delete(ci)
    cart.restaurant_id = None
    db.commit()
    db.refresh(order)
    items = [
        OrderItemOut(id=oi.id, dish_id=oi.dish_id, dish_name=oi.dish_name, quantity=oi.quantity, unit_price=float(oi.unit_price))
        for oi in order.items
    ]
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        status=order.status,
        total_amount=float(order.total_amount),
        address=order.address,
        created_at=order.created_at,
        items=items,
    )


def list_orders_service(user: User, db: Session) -> list[OrderOut]:
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id)).all()
    return [_order_out(o, db) for o in orders]


def get_order_service(user: User, db: Session, order_id: int) -> OrderOut:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    return _order_out(order, db)


def cancel_order_service(user: User, db: Session, order_id: int) -> OrderOut:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in ("PLACED", "ACCEPTED"):
        raise HTTPException(status_code=409, detail="Order cannot be cancelled in this status")
    result = db.execute(update(Order).where(Order.id == order_id, Order.status == order.status).values(status="CANCELLED"))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Order cannot be cancelled")
    db.commit()
    db.refresh(order)
    return _order_out(order, db)


def _order_out(order: Order, db: Session) -> OrderOut:
    items = [OrderItemOut(id=oi.id, dish_id=oi.dish_id, dish_name=oi.dish_name, quantity=oi.quantity, unit_price=float(oi.unit_price)) for oi in order.items]
    return OrderOut(id=order.id, user_id=order.user_id, status=order.status, total_amount=float(order.total_amount), address=order.address, created_at=order.created_at, items=items)
