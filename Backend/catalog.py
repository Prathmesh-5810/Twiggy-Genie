from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from deps import get_optional_user
from eta import compute_eta, is_open_now
from models import Dish, Restaurant, User
from schemas import DishOut, RestaurantOut

router = APIRouter(tags=["catalog"])


def _resolve_coords(
    lat: float | None,
    lng: float | None,
    user: User | None,
) -> tuple[float | None, float | None]:
    if lat is not None and lng is not None:
        return lat, lng
    if user is not None and user.lat is not None and user.lng is not None:
        return user.lat, user.lng
    return None, None


def _open_restaurant_ids(db: Session) -> set[str]:
    restaurants = db.scalars(select(Restaurant)).all()
    return {r.id for r in restaurants if is_open_now(r.open_hours, r.is_open)}


def _min_prep_by_restaurant(
    db: Session,
    restaurant_ids: list[str],
) -> dict[str, int]:
    if not restaurant_ids:
        return {}
    stmt = (
        select(Dish.restaurant_id, func.min(Dish.prep_minutes))
        .where(Dish.restaurant_id.in_(restaurant_ids))
        .group_by(Dish.restaurant_id)
    )
    return {rest_id: int(min_prep) for rest_id, min_prep in db.execute(stmt)}


def _restaurant_out(
    rest: Restaurant,
    min_prep: int | None,
    user_lat: float | None,
    user_lng: float | None,
) -> RestaurantOut:
    eta = compute_eta(
        min_prep if min_prep is not None else 0,
        rest.lat,
        rest.lng,
        user_lat,
        user_lng,
    )
    return RestaurantOut(
        id=rest.id,
        name=rest.name,
        city=rest.city,
        cuisine=rest.cuisine,
        description=rest.description,
        lat=rest.lat,
        lng=rest.lng,
        rating=rest.rating,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        price_band=rest.price_band,
        open_now=is_open_now(rest.open_hours, rest.is_open),
        distance_km=eta["distance_km"],
        travel_minutes=eta["travel_minutes"],
        eta_minutes=eta["eta_minutes"] if min_prep is not None else None,
        eta_label=eta["eta_label"] if min_prep is not None else None,
    )


def _dish_out(
    dish: Dish,
    restaurant: Restaurant,
    user_lat: float | None,
    user_lng: float | None,
) -> DishOut:
    eta = compute_eta(
        dish.prep_minutes,
        restaurant.lat,
        restaurant.lng,
        user_lat,
        user_lng,
    )
    return DishOut(
        id=dish.id,
        name=dish.name,
        restaurant_id=dish.restaurant_id,
        restaurant_name=restaurant.name,
        restaurant_city=restaurant.city,
        cuisine=restaurant.cuisine,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        distance_km=eta["distance_km"],
        travel_minutes=eta["travel_minutes"],
        eta_minutes=eta["eta_minutes"],
        eta_label=eta["eta_label"],
    )


def _apply_restaurant_filters(
    stmt: Any,
    *,
    city: str | None,
    cuisine: str | None,
    max_price: int | None,
    min_rating: float | None,
    veg: bool | None,
    jain_friendly: bool | None,
    spice_level: int | None,
    open_ids: set[str],
    open_now: bool | None,
) -> Any:
    if city is not None:
        stmt = stmt.where(Restaurant.city.ilike(f"%{city}%"))
    if cuisine is not None:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if max_price is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    dish_conditions: list[Any] = []
    if veg is not None:
        dish_conditions.append(Dish.veg_type == "veg" if veg else Dish.veg_type != "veg")
    if jain_friendly is not None:
        dish_conditions.append(Dish.jain_friendly == jain_friendly)
    if spice_level is not None:
        dish_conditions.append(Dish.spice_level <= spice_level)
    if dish_conditions:
        stmt = stmt.where(
            select(Dish.id)
            .where(Dish.restaurant_id == Restaurant.id, *dish_conditions)
            .exists()
        )

    if open_now is not None:
        if open_now:
            stmt = stmt.where(Restaurant.id.in_(open_ids))
        elif open_ids:
            stmt = stmt.where(~Restaurant.id.in_(open_ids))
    return stmt


def _apply_dish_filters(
    stmt: Any,
    *,
    restaurant_id: str | None,
    city: str | None,
    cuisine: str | None,
    max_price: int | None,
    min_rating: float | None,
    veg: bool | None,
    jain_friendly: bool | None,
    spice_level: int | None,
    open_ids: set[str],
    open_now: bool | None,
) -> Any:
    if restaurant_id is not None:
        stmt = stmt.where(Dish.restaurant_id == restaurant_id)
    if city is not None:
        stmt = stmt.where(Restaurant.city.ilike(f"%{city}%"))
    if cuisine is not None:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_rating is not None:
        stmt = stmt.where(Dish.rating >= min_rating)
    if veg is not None:
        stmt = stmt.where(Dish.veg_type == "veg" if veg else Dish.veg_type != "veg")
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly == jain_friendly)
    if spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= spice_level)
    if open_now is not None:
        if open_now:
            stmt = stmt.where(Restaurant.id.in_(open_ids))
        elif open_ids:
            stmt = stmt.where(~Restaurant.id.in_(open_ids))
    return stmt


@router.get("/api/restaurants", response_model=list[RestaurantOut])
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    price: int | None = Query(default=None, ge=0),
    
    rating: float | None = None,
    veg: bool | None = None,
    
    jain_friendly: bool | None = None,
    
    spice_level: int | None = Query(default=None, ge=0),
    open_now: bool | None = None,
    lat: float | None = None,
    lng: float | None = None,
    
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[RestaurantOut]:
    max_price = price
    want_veg = veg
    want_jain = jain_friendly
    open_ids = _open_restaurant_ids(db) if open_now is not None else set()

    stmt = select(Restaurant)
    stmt = _apply_restaurant_filters(
        stmt,
        city=city,
        cuisine=cuisine,
        max_price=max_price,
        min_rating=rating,
        veg=want_veg,
        jain_friendly=want_jain,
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


@router.get("/api/restaurants/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant(
    restaurant_id: str,
    lat: float | None = None,
    lng: float | None = None,
    
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> RestaurantOut:
    rest = db.get(Restaurant, restaurant_id)
    if rest is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    min_prep = _min_prep_by_restaurant(db, [rest.id]).get(rest.id)
    user_lat, user_lng = _resolve_coords(lat, lng, user)
    return _restaurant_out(rest, min_prep, user_lat, user_lng)


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=list[DishOut])
def restaurant_menu(
    restaurant_id: str,
    city: str | None = None,
    cuisine: str | None = None,
    price: int | None = Query(default=None, ge=0),
    
    rating: float | None = None,
    veg: bool | None = None,
    
    jain_friendly: bool | None = None,
    
    spice_level: int | None = Query(default=None, ge=0),
    open_now: bool | None = None,
    lat: float | None = None,
    lng: float | None = None,
    
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[DishOut]:
    rest = db.get(Restaurant, restaurant_id)
    if rest is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    max_price_value = price
    want_veg = veg
    want_jain = jain_friendly
    open_ids = _open_restaurant_ids(db) if open_now is not None else set()

    stmt = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    stmt = _apply_dish_filters(
        stmt,
        restaurant_id=restaurant_id,
        city=city,
        cuisine=cuisine,
        max_price=max_price_value,
        min_rating=rating,
        veg=want_veg,
        jain_friendly=want_jain,
        spice_level=spice_level,
        open_ids=open_ids,
        open_now=open_now,
    )

    dishes = list(db.scalars(stmt.order_by(Dish.id)).all())
    user_lat, user_lng = _resolve_coords(lat, lng, user)
    return [_dish_out(dish, rest, user_lat, user_lng) for dish in dishes]


@router.get("/api/dishes", response_model=list[DishOut])
def list_dishes(
    restaurant_id: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    price: int | None = Query(default=None, ge=0),
    
    rating: float | None = None,
    veg: bool | None = None,
    
    jain_friendly: bool | None = None,
    
    spice_level: int | None = Query(default=None, ge=0),
    open_now: bool | None = None,
    lat: float | None = None,
    lng: float | None = None,
    
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[DishOut]:
    max_price_value = price
    want_veg = veg
    want_jain = jain_friendly
    open_ids = _open_restaurant_ids(db) if open_now is not None else set()

    stmt = select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    stmt = _apply_dish_filters(
        stmt,
        restaurant_id=restaurant_id,
        city=city,
        cuisine=cuisine,
        max_price=max_price_value,
        min_rating=rating,
        veg=want_veg,
        jain_friendly=want_jain,
        spice_level=spice_level,
        open_ids=open_ids,
        open_now=open_now,
    )

    dishes = list(db.scalars(stmt.order_by(Dish.id)).all())
    restaurants = (
        {
            r.id: r
            for r in db.scalars(
                select(Restaurant).where(
                    Restaurant.id.in_({d.restaurant_id for d in dishes})
                )
            ).all()
        }
        if dishes
        else {}
    )
    user_lat, user_lng = _resolve_coords(lat, lng, user)
    return [
        _dish_out(dish, restaurants[dish.restaurant_id], user_lat, user_lng)
        for dish in dishes
    ]


@router.get("/api/dishes/{dish_id}", response_model=DishOut)
def get_dish(
    dish_id: str,
    lat: float | None = None,
    lng: float | None = None,
    
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> DishOut:
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")
    rest = db.get(Restaurant, dish.restaurant_id)
    if rest is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    user_lat, user_lng = _resolve_coords(lat, lng, user)
    return _dish_out(dish, rest, user_lat, user_lng)