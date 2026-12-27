import jwt

from fastapi import HTTPException
from mcp.server.mcpserver import MCPServer, Context
from contextlib import asynccontextmanager
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp

from security import decode_access_token
from database import SessionLocal
from models import User, Restaurant, Dish
from catalog import (
    _open_restaurant_ids,
    _resolve_coords,
    _restaurant_out,
    _dish_out,
    _apply_restaurant_filters,
    _apply_dish_filters,
    _min_prep_by_restaurant,
)
from schemas import AddCartItemRequest, OrderPlaceRequest, OrderPreviewRequest

from services import (
    add_cart_item,
    cancel_order_service,
    cart_response,
    clear_cart_service,
    delete_cart_item,
    get_order_service,
    list_orders_service,
    place_order_service,
    preview_order_service,
    _get_cart,
)

mcp = MCPServer(name="Twiggy Genie", instructions="Twiggy Genie food ordering MCP server")


def _require_user(ctx: Context, db) -> User:
    headers = ctx.headers or {}
    auth = headers.get("authorization") or headers.get("Authorization") or ""
    if not auth.startswith("Bearer "):
        raise ValueError("Missing or invalid bearer token")
    token = auth[len("Bearer "):].strip()
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise ValueError("Invalid or expired token")
    if payload.get("type") not in (None, "access", "eval"):
        raise ValueError("Invalid token type")
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("User not found")
    return user


def _run(fn):
    try:
        return fn()
    except HTTPException as exc:
        raise ValueError(exc.detail)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(str(exc))


@mcp.tool()
def search_restaurants(
    ctx: Context,
    city: str | None = None,
    cuisine: str | None = None,
    price: int | None = None,
    rating: float | None = None,
    veg: bool | None = None,
    jain_friendly: bool | None = None,
    spice_level: int | None = None,
    open_now: bool | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> list:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            open_ids = _open_restaurant_ids(db) if open_now is not None else set()
            from sqlalchemy import select
            stmt = select(Restaurant)
            stmt = _apply_restaurant_filters(
                stmt,
                city=city,
                cuisine=cuisine,
                max_price=price,
                min_rating=rating,
                veg=veg,
                jain_friendly=jain_friendly,
                spice_level=spice_level,
                open_ids=open_ids,
                open_now=open_now,
            )
            restaurants = list(db.scalars(stmt.order_by(Restaurant.id)).all())
            min_prep = _min_prep_by_restaurant(db, [r.id for r in restaurants])
            user_lat, user_lng = _resolve_coords(lat, lng, user)
            return [
                _restaurant_out(rest, min_prep.get(rest.id), user_lat, user_lng)
                for rest in restaurants
            ]
        finally:
            db.close()

    return _run(run)


@mcp.tool()
def get_menu(
    ctx: Context,
    restaurant_id: str,
    lat: float | None = None,
    lng: float | None = None,
) -> list:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            rest = db.get(Restaurant, restaurant_id)
            if rest is None:
                raise ValueError("Restaurant not found")
            from sqlalchemy import select
            stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
            dishes = list(db.scalars(stmt.order_by(Dish.id)).all())
            user_lat, user_lng = _resolve_coords(lat, lng, user)
            return [_dish_out(dish, rest, user_lat, user_lng) for dish in dishes]
        finally:
            db.close()

    return _run(run)


@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> dict:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            return add_cart_item(user, db, AddCartItemRequest(dish_id=dish_id, quantity=quantity))
        finally:
            db.close()

    return _run(run).model_dump()


@mcp.tool()
def view_cart(ctx: Context) -> dict:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            cart = _get_cart(user, db)
            return cart_response(cart, user, db)
        finally:
            db.close()

    return _run(run).model_dump()


@mcp.tool()
def preview_order(
    ctx: Context, address: str | None = None, high_value_confirmed: bool = False
) -> dict:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            return preview_order_service(
                user, db, OrderPreviewRequest(address=address, high_value_confirmed=high_value_confirmed)
            )
        finally:
            db.close()

    return _run(run).model_dump()


@mcp.tool()
def place_order(ctx: Context, confirmation_id: int, high_value_confirmed: bool = False) -> dict:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            return place_order_service(
                user, db, OrderPlaceRequest(confirmation_id=confirmation_id, high_value_confirmed=high_value_confirmed)
            )
        finally:
            db.close()

    return _run(run).model_dump()


@mcp.tool()
def track_order(ctx: Context, order_id: int) -> dict:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            return get_order_service(user, db, order_id)
        finally:
            db.close()

    return _run(run).model_dump()


@mcp.tool()
def cancel_order(ctx: Context, order_id: int) -> dict:
    def run():
        db = SessionLocal()
        try:
            user = _require_user(ctx, db)
            return cancel_order_service(user, db, order_id)
        finally:
            db.close()

    return _run(run).model_dump()


mcp.streamable_http_app()  # lazily create the session manager
session_manager = mcp.session_manager
app = StreamableHTTPASGIApp(session_manager)

_MCP_STARTED = False


@asynccontextmanager
async def mcp_lifespan():
    global _MCP_STARTED
    if not _MCP_STARTED:
        async with session_manager.run():
            _MCP_STARTED = True
            yield
    else:
        yield
