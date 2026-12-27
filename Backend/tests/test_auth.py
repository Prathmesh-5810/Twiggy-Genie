import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth import eval_router, router as auth_router
from database import get_db
from models import Base, User
from profiles import router as profile_router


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
    test_app = FastAPI()
    test_app.include_router(auth_router)
    test_app.include_router(eval_router)
    test_app.include_router(profile_router)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = override_get_db
    with TestClient(test_app) as client:
        yield client
    test_app.dependency_overrides.clear()


def register(client, **overrides):
    payload = {
        "name": "Test User",
        "email": "tester@example.com",
        "password": "password123",
        "address": "1 Test St",
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": [],
        "default_budget": 500,
    }
    payload.update(overrides)
    if "budget" in payload and "default_budget" not in overrides:
        payload["default_budget"] = payload["budget"]
    return client.post("/api/auth/register", json=payload)


def test_register_login_and_profile(client):
    response = register(client, allergens=["peanuts"], budget=600)
    assert response.status_code == 201
    body = response.json()
    token = body["token"]
    assert body["access_token"] == token
    assert body["user"]["email"] == "tester@example.com"
    assert body["user"]["diet"] == "veg"
    assert body["user"]["allergens"] == ["peanut"]
    assert body["user"]["default_budget"] == 600
    assert body["user"]["budget"] == 600

    headers = {"Authorization": f"Bearer {token}"}
    profile = client.get("/api/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["name"] == "Test User"

    updated = client.patch(
        "/api/me",
        headers=headers,
        json={"budget": 800, "city": "Mumbai", "diet": "jain"},
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["default_budget"] == 800
    assert data["budget"] == 800
    assert data["city"] == "Mumbai"
    assert data["diet"] == "jain"
    assert data["name"] == "Test User"
    assert data["allergens"] == ["peanut"]

    login = client.post(
        "/api/auth/login",
        json={"email": "TESTER@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    login_token = login.json()["token"]
    me = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {login_token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "tester@example.com"


def test_registration_validation_and_duplicates(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409

    assert (
        client.post(
            "/api/auth/register",
            json={"email": "short@example.com", "password": "short"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/auth/register",
            json={
                "name": "Invalid Diet",
                "email": "diet@example.com",
                "password": "password123",
                "diet": "keto",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/auth/register",
            json={
                "name": "Invalid City",
                "email": "city@example.com",
                "password": "password123",
                "city": "Paris",
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/auth/register",
            json={
                "name": "Invalid Allergen",
                "email": "allergen@example.com",
                "password": "password123",
                "allergens": ["fish"],
            },
        ).status_code
        == 422
    )


def test_protected_routes_require_token(client):
    assert client.get("/api/me").status_code == 401
    assert (
        client.get(
            "/api/me",
            headers={"Authorization": "Bearer not-a-jwt"},
        ).status_code
        == 401
    )


def test_password_is_hashed(client, session_factory):
    register(client)
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "tester@example.com"))
        assert user is not None
        assert user.password_hash != "password123"
        assert user.password_hash.startswith("$argon2")


def test_eval_token_creates_fresh_user(client, session_factory):
    response = client.post(
        "/api/eval/token",
        json={
            "diet": "nonveg",
            "allergens": ["gluten", "peanuts"],
            "city": "Hyderabad",
            "budget": 700,
        },
    )
    assert response.status_code == 200
    assert set(response.json()) == {"token"}
    token = response.json()["token"]

    headers = {"Authorization": f"Bearer {token}"}
    profile = client.get("/api/me", headers=headers)
    assert profile.status_code == 200
    data = profile.json()
    assert data["diet"] == "nonveg"
    assert data["allergens"] == ["gluten", "peanut"]
    assert data["city"] == "Hyderabad"
    assert data["default_budget"] == 700

    second = client.post("/api/eval/token", json={})
    assert second.status_code == 200
    assert second.json()["token"] != token

    with session_factory() as db:
        count = db.scalar(select(func.count()).select_from(User))
    assert count == 2


def test_eval_token_defaults(client):
    response = client.post("/api/eval/token")
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['token']}"}
    profile = client.get("/api/me", headers=headers)
    assert profile.status_code == 200
    data = profile.json()
    assert data["diet"] == "veg"
    assert data["city"] == "Bengaluru"
    assert data["default_budget"] == 500
    assert data["allergens"] == []


def test_profile_update_aliases(client):
    token = register(client).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    for path in ("/api/me",):
        response = client.patch(
            path,
            headers=headers,
            json={"default_budget": 650},
        )
        assert response.status_code == 200
        assert response.json()["default_budget"] == 650


def test_nested_profile_registration(client):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "nested@example.com",
            "password": "password123",
            "profile": {
                "name": "Nested User",
                "address": "2 Nested Rd",
                "city": "Pune",
                "diet": "eggetarian",
                "allergens": ["tree nuts"],
                "default_budget": 400,
            },
        },
    )
    assert response.status_code == 201
    user = response.json()["user"]
    assert user["name"] == "Nested User"
    assert user["address"] == "2 Nested Rd"
    assert user["city"] == "Pune"
    assert user["diet"] == "eggetarian"
    assert user["allergens"] == ["tree_nut"]
    assert user["default_budget"] == 400


def test_canonical_auth_paths_and_removed_routes(client):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Canonical User",
            "email": "canonical@example.com",
            "password": "password123",
        },
    )
    assert response.status_code == 201
    token = response.json()["token"]

    login = client.post(
        "/api/auth/login",
        json={"email": "canonical@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    assert login.json()["token"] == token

    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200

    assert client.post("/api/register", json={}).status_code == 404
    assert client.post("/api/signup", json={}).status_code == 404
    assert client.post("/api/login", json={}).status_code == 404
    assert client.get("/api/auth/me").status_code == 404
    assert client.get("/api/profile").status_code == 404
    assert client.patch("/api/profile", json={}).status_code == 404
    assert client.put("/api/me", json={}).status_code == 405


def test_eval_latlng_persisted(client):
    response = client.post(
        "/api/eval/token",
        json={
            "city": "Bengaluru",
            "lat": 13.04221,
            "lng": 77.61355,
        },
    )
    assert response.status_code == 200
    assert set(response.json()) == {"token"}
    token = response.json()["token"]

    me = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["lat"] == 13.04221
    assert me.json()["lng"] == 77.61355