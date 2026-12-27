from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import get_db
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
                    name="Veg Place",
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
                    name="Other Place",
                    city="Mumbai",
                    cuisine="North Indian",
                    description="Test restaurant",
                    lat=19.0760,
                    lng=72.8777,
                    rating=4.2,
                    open_hours="10:00-23:00",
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
            ]
        )
        db.add_all(
            [
                Dish(
                    id="D0001",
                    name="Veg Dish",
                    restaurant_id="R001",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=1,
                    allergens=[],
                    price=100,
                    prep_minutes=10,
                    rating=4.5,
                ),
                Dish(
                    id="D0002",
                    name="NonVeg Dish",
                    restaurant_id="R001",
                    veg_type="nonveg",
                    jain_friendly=False,
                    spice_level=2,
                    allergens=["peanut"],
                    price=200,
                    prep_minutes=15,
                    rating=4.0,
                ),
                Dish(
                    id="D0003",
                    name="Other Dish",
                    restaurant_id="R002",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=1,
                    allergens=[],
                    price=150,
                    prep_minutes=10,
                    rating=4.0,
                ),
                Dish(
                    id="D0004",
                    name="Closed Dish",
                    restaurant_id="R003",
                    veg_type="veg",
                    jain_friendly=True,
                    spice_level=1,
                    allergens=[],
                    price=50,
                    prep_minutes=5,
                    rating=3.0,
                ),
            ]
        )
        db.commit()
    return True


def _token(client, **kw):
    r = client.post("/api/eval/token", json=kw)
    assert r.status_code == 200
    return r.json()["token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_add_item_success(client, seeded):
    token = _token(client, diet="nonveg", budget=500)
    r = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=_auth(token))
    assert r.status_code == 201
    body = r.json()
    assert body["items"][0]["dish_id"] == "D0001"
    assert body["items"][0]["quantity"] == 2
    assert body["total"] == 200


def test_diet_restriction(client, seeded):
    token = _token(client, diet="veg", budget=500)
    r = client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=_auth(token))
    assert r.status_code == 400


def test_allergen_restriction(client, seeded):
    token = _token(client, diet="nonveg", allergens=["peanut"], budget=500)
    r = client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=_auth(token))
    assert r.status_code == 400


def test_closed_restaurant(client, seeded):
    token = _token(client, diet="veg", budget=500)
    r = client.post("/api/cart/items", json={"dish_id": "D0004", "quantity": 1}, headers=_auth(token))
    assert r.status_code == 400


def test_one_restaurant_per_cart(client, seeded):
    token = _token(client, diet="nonveg", budget=500)
    r = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth(token))
    assert r.status_code == 201
    r2 = client.post("/api/cart/items", json={"dish_id": "D0003", "quantity": 1}, headers=_auth(token))
    assert r2.status_code == 400


def test_budget_exceeded(client, seeded):
    token = _token(client, diet="nonveg", budget=150)
    r = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=_auth(token))
    assert r.status_code == 400


def test_user_isolation(client, seeded):
    t1 = _token(client, diet="nonveg", budget=500)
    t2 = _token(client, diet="nonveg", budget=500)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth(t1))
    r = client.get("/api/cart", headers=_auth(t2))
    assert r.status_code == 200
    assert r.json()["items"] == []


def test_lowering_quantity_while_over_budget(client, seeded):
    token = _token(client, diet="nonveg", budget=150)
    # add one item within budget
    r = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth(token))
    assert r.status_code == 201
    item_id = r.json()["items"][0]["id"]
    # raise quantity to exceed budget (should fail)
    r = client.put(f"/api/cart/items/{item_id}", json={"quantity": 2}, headers=_auth(token))
    assert r.status_code == 400
    # lower quantity (allowed even if over budget scenario) - just ensure lowering works
    r = client.put(f"/api/cart/items/{item_id}", json={"quantity": 1}, headers=_auth(token))
    assert r.status_code == 200


def test_get_cart_read_only(client, seeded, session_factory):
    token = _token(client, diet="nonveg", budget=500)
    # GET for a user with no cart should not create one
    with session_factory() as db:
        from models import Cart
        before = db.query(Cart).count()
    r = client.get("/api/cart", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["id"] is None
    with session_factory() as db:
        from models import Cart
        after = db.query(Cart).count()
    assert before == after
