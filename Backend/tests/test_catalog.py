from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import get_db
from eta import is_open_now
from main import app
from models import Base, Dish, Restaurant


@pytest.fixture()
def engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return engine


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(session_factory):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded(client, session_factory):
    with session_factory() as db:
        db.add_all(
            [
                Restaurant(
                    id="R001",
                    name="Chaat Hub 1",
                    city="Bengaluru",
                    cuisine="South Indian",
                    description="Test restaurant",
                    lat=13.04221,
                    lng=77.61355,
                    rating=4.7,
                    open_hours="10:00-23:00",
                    is_open=True,
                    price_band=2,
                ),
                Restaurant(
                    id="R002",
                    name="Night Bites",
                    city="Mumbai",
                    cuisine="North Indian",
                    description="Test restaurant",
                    lat=19.0760,
                    lng=72.8777,
                    rating=4.2,
                    open_hours="18:00-02:00",
                    is_open=True,
                    price_band=3,
                ),
                Restaurant(
                    id="R003",
                    name="Closed Place",
                    city="Delhi",
                    cuisine="Chinese",
                    description="Test restaurant",
                    lat=28.6139,
                    lng=77.2090,
                    rating=3.5,
                    open_hours="10:00-23:00",
                    is_open=False,
                    price_band=1,
                ),
                Restaurant(
                    id="R004",
                    name="Egg House",
                    city="Bengaluru",
                    cuisine="Chinese",
                    description="Test restaurant",
                    lat=12.9352,
                    lng=77.6245,
                    rating=4.0,
                    open_hours="10:00-23:00",
                    is_open=True,
                    price_band=2,
                ),
            ]
        )
        db.add_all(
            [
                Dish(
                    id="D0001",
                    restaurant_id="R001",
                    name="Mysore Masala Dosa",
                    veg_type="veg",
                    jain_friendly=False,
                    spice_level=4,
                    allergens=[],
                    price=343,
                    prep_minutes=10,
                    rating=4.1,
                ),
                Dish(
                    id="D0002",
                    restaurant_id="R001",
                    name="Paneer Plate",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=0,
                    allergens=["dairy"],
                    price=200,
                    prep_minutes=15,
                    rating=4.0,
                ),
                Dish(
                    id="D0003",
                    restaurant_id="R001",
                    name="Chicken Curry",
                    veg_type="nonveg",
                    jain_friendly=False,
                    spice_level=3,
                    allergens=["gluten", "tree_nut"],
                    price=400,
                    prep_minutes=20,
                    rating=3.8,
                ),
                Dish(
                    id="D0004",
                    restaurant_id="R001",
                    name="Egg Fried Rice",
                    veg_type="egg",
                    jain_friendly=False,
                    spice_level=2,
                    allergens=["egg", "gluten"],
                    price=250,
                    prep_minutes=12,
                    rating=4.2,
                ),
                Dish(
                    id="D0005",
                    restaurant_id="R002",
                    name="Prawn Curry",
                    veg_type="nonveg",
                    jain_friendly=False,
                    spice_level=5,
                    allergens=["shellfish"],
                    price=500,
                    prep_minutes=25,
                    rating=4.5,
                ),
                Dish(
                    id="D0006",
                    restaurant_id="R002",
                    name="Jain Thali",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=1,
                    allergens=[],
                    price=250,
                    prep_minutes=12,
                    rating=4.2,
                ),
                Dish(
                    id="D0007",
                    restaurant_id="R003",
                    name="Dumplings",
                    veg_type="veg",
                    jain_friendly=False,
                    spice_level=2,
                    allergens=["gluten"],
                    price=150,
                    prep_minutes=8,
                    rating=3.0,
                ),
                Dish(
                    id="D0008",
                    restaurant_id="R004",
                    name="Egg Curry",
                    veg_type="egg",
                    jain_friendly=False,
                    spice_level=4,
                    allergens=["egg"],
                    price=180,
                    prep_minutes=10,
                    rating=3.9,
                ),
                Dish(
                    id="D0009",
                    restaurant_id="R004",
                    name="Veg Fried Rice",
                    veg_type="veg",
                    jain_friendly=False,
                    spice_level=0,
                    allergens=[],
                    price=120,
                    prep_minutes=10,
                    rating=4.0,
                ),
            ]
        )
        db.commit()
    return client


def ids(response):
    return [item["id"] for item in response.json()]


def test_restaurants_list_and_filters(seeded):
    response = seeded.get("/api/restaurants")
    assert response.status_code == 200
    assert ids(response) == ["R001", "R002", "R003", "R004"]

    assert ids(seeded.get("/api/restaurants?city=Mumbai")) == ["R002"]
    assert ids(seeded.get("/api/restaurants?cuisine=Chinese")) == ["R003", "R004"]
    assert ids(seeded.get("/api/restaurants?price=2")) == ["R001", "R003", "R004"]
    assert ids(seeded.get("/api/restaurants?rating=4.2")) == ["R001", "R002"]
    assert ids(seeded.get("/api/restaurants?veg=false")) == ["R001", "R002", "R004"]
    assert ids(seeded.get("/api/restaurants?jain_friendly=true")) == ["R001", "R002"]
    assert ids(seeded.get("/api/restaurants?spice_level=0")) == ["R001", "R004"]

    assert "R003" not in ids(seeded.get("/api/restaurants?open_now=true"))
    assert "R003" in ids(seeded.get("/api/restaurants?open_now=false"))


def test_restaurant_detail_and_404(seeded):
    response = seeded.get("/api/restaurants/R001")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "R001"
    assert body["name"] == "Chaat Hub 1"
    assert body["price_band"] == 2
    assert isinstance(body["open_now"], bool)
    assert body["eta_label"] in ("precise", "city-level")

    closed = seeded.get("/api/restaurants/R003")
    assert closed.status_code == 200
    assert closed.json()["is_open"] is False
    assert closed.json()["open_now"] is False

    assert seeded.get("/api/restaurants/NOPE").status_code == 404


def test_menu_and_filters(seeded):
    assert ids(seeded.get("/api/restaurants/R001/menu")) == [
        "D0001",
        "D0002",
        "D0003",
        "D0004",
    ]
    assert ids(seeded.get("/api/restaurants/R001/menu?veg=true")) == ["D0001", "D0002"]
    assert ids(seeded.get("/api/restaurants/R001/menu?veg=false")) == ["D0003", "D0004"]
    assert ids(seeded.get("/api/restaurants/R001/menu?spice_level=0")) == ["D0002"]
    assert ids(seeded.get("/api/restaurants/R001/menu?price=250")) == ["D0002", "D0004"]
    assert ids(
        seeded.get("/api/restaurants/R001/menu?jain_friendly=true")
    ) == ["D0002"]
    assert ids(seeded.get("/api/restaurants/R001/menu?rating=4.05")) == [
        "D0001",
        "D0004",
    ]
    assert seeded.get("/api/restaurants/NOPE/menu").status_code == 404


def test_dishes_list_and_filters(seeded):
    assert ids(seeded.get("/api/dishes")) == [f"D000{i}" for i in range(1, 10)]
    assert ids(seeded.get("/api/dishes?restaurant_id=R002")) == ["D0005", "D0006"]
    assert ids(seeded.get("/api/dishes?veg=true")) == [
        "D0001",
        "D0002",
        "D0006",
        "D0007",
        "D0009",
    ]
    assert ids(seeded.get("/api/dishes?veg=false")) == [
        "D0003",
        "D0004",
        "D0005",
        "D0008",
    ]
    assert ids(seeded.get("/api/dishes?spice_level=0")) == ["D0002", "D0009"]
    assert ids(seeded.get("/api/dishes?price=250")) == [
        "D0002",
        "D0004",
        "D0006",
        "D0007",
        "D0008",
        "D0009",
    ]
    assert ids(seeded.get("/api/dishes?jain_friendly=true")) == ["D0002", "D0006"]
    assert ids(seeded.get("/api/dishes?city=Mumbai")) == ["D0005", "D0006"]
    assert ids(seeded.get("/api/dishes?rating=4.2")) == ["D0004", "D0005", "D0006"]
    assert "D0007" not in ids(seeded.get("/api/dishes?open_now=true"))
    assert "D0007" in ids(seeded.get("/api/dishes?open_now=false"))


def test_dish_detail_and_404(seeded):
    response = seeded.get("/api/dishes/D0001")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "D0001"
    assert body["restaurant_name"] == "Chaat Hub 1"
    assert body["eta_label"] in ("precise", "city-level")
    assert seeded.get("/api/dishes/NOPE").status_code == 404


def test_eta_precise_and_city_level(seeded):
    precise = seeded.get(
        "/api/dishes/D0001?lat=13.04221&lng=77.61355"
    ).json()
    assert precise["eta_label"] == "precise"
    assert precise["distance_km"] == 0.0
    assert precise["travel_minutes"] == 0
    assert precise["eta_minutes"] == 10

    city_level = seeded.get("/api/dishes/D0001").json()
    assert city_level["eta_label"] == "city-level"
    assert city_level["distance_km"] is None
    assert city_level["travel_minutes"] == 20
    assert city_level["eta_minutes"] == 30

    far = seeded.get(
        "/api/dishes/D0001?lat=28.6139&lng=77.2090"
    ).json()
    assert far["eta_label"] == "precise"
    assert far["distance_km"] > 0
    assert far["travel_minutes"] > 0
    assert far["eta_minutes"] == 10 + far["travel_minutes"]

    restaurant = seeded.get(
        "/api/restaurants/R001?lat=13.04221&lng=77.61355"
    ).json()
    assert restaurant["eta_label"] == "precise"
    assert restaurant["eta_minutes"] == 10

    restaurant_city = seeded.get("/api/restaurants/R001").json()
    assert restaurant_city["eta_label"] == "city-level"
    assert restaurant_city["eta_minutes"] == 30


def test_coords_fallback_from_registered_user(seeded):
    register = seeded.post(
        "/api/auth/register",
        json={
            "name": "Coords User",
            "email": "coords@example.com",
            "password": "password123",
            "lat": 13.04221,
            "lng": 77.61355,
        },
    )
    assert register.status_code == 201
    token = register.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = seeded.get("/api/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["lat"] == 13.04221
    assert me.json()["lng"] == 77.61355

    dish = seeded.get("/api/dishes/D0001", headers=headers)
    assert dish.status_code == 200
    assert dish.json()["eta_label"] == "precise"
    assert dish.json()["eta_minutes"] == 10


def test_eval_latlng_coords_fallback(seeded):
    response = seeded.post(
        "/api/eval/token",
        json={"lat": 13.04221, "lng": 77.61355},
    )
    assert response.status_code == 200
    token = response.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = seeded.get("/api/me", headers=headers)
    assert me.json()["lat"] == 13.04221
    assert me.json()["lng"] == 77.61355

    dish = seeded.get("/api/dishes/D0001", headers=headers)
    assert dish.json()["eta_label"] == "precise"
    assert dish.json()["eta_minutes"] == 10


def test_open_hours_handles_overnight_and_ist():
    assert is_open_now("18:00-02:00", True, datetime(2026, 1, 1, 23, 0))
    assert is_open_now("18:00-02:00", True, datetime(2026, 1, 2, 1, 0))
    assert not is_open_now("18:00-02:00", True, datetime(2026, 1, 1, 12, 0))
    assert not is_open_now("18:00-02:00", True, datetime(2026, 1, 2, 2, 0))
    assert is_open_now("10:00-23:00", True, datetime(2026, 1, 1, 10, 0))
    assert is_open_now("10:00-23:00", True, datetime(2026, 1, 1, 22, 59))
    assert not is_open_now("10:00-23:00", True, datetime(2026, 1, 1, 23, 0))
    assert not is_open_now("10:00-23:00", False, datetime(2026, 1, 1, 12, 0))