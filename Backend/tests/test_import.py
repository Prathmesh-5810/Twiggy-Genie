import json

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, Dish, Restaurant
from scripts.import_data import DEFAULT_DATA_DIR, import_data


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


def _count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def _write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def test_import_counts(session):
    stats = import_data(
        session,
        DEFAULT_DATA_DIR / "restaurants.json",
        DEFAULT_DATA_DIR / "dishes.json",
    )

    assert _count(session, Restaurant) == 120
    assert _count(session, Dish) == 3000
    assert stats["restaurants"] == {"created": 120, "updated": 0}
    assert stats["dishes"] == {"created": 3000, "updated": 0}
    assert session.get(Restaurant, "R001") is not None
    assert session.get(Dish, "D0001") is not None
    assert session.get(Dish, "D3000") is not None


def test_import_is_idempotent(session):
    import_data(
        session,
        DEFAULT_DATA_DIR / "restaurants.json",
        DEFAULT_DATA_DIR / "dishes.json",
    )
    stats = import_data(
        session,
        DEFAULT_DATA_DIR / "restaurants.json",
        DEFAULT_DATA_DIR / "dishes.json",
    )

    assert _count(session, Restaurant) == 120
    assert _count(session, Dish) == 3000
    assert stats["restaurants"] == {"created": 0, "updated": 120}
    assert stats["dishes"] == {"created": 0, "updated": 3000}
    assert session.get(Restaurant, "R001").id == "R001"
    assert session.get(Dish, "D0001").id == "D0001"
    assert session.get(Dish, "D3000").id == "D3000"


def test_import_updates_existing_records(session, tmp_path):
    import_data(
        session,
        DEFAULT_DATA_DIR / "restaurants.json",
        DEFAULT_DATA_DIR / "dishes.json",
    )

    restaurants = json.loads(
        (DEFAULT_DATA_DIR / "restaurants.json").read_text(encoding="utf-8")
    )
    dishes = json.loads(
        (DEFAULT_DATA_DIR / "dishes.json").read_text(encoding="utf-8")
    )
    dishes[0]["name"] = "Updated Dosa"
    dishes[0]["price"] += 25

    restaurants_path = tmp_path / "restaurants.json"
    dishes_path = tmp_path / "dishes.json"
    _write_json(restaurants_path, restaurants)
    _write_json(dishes_path, dishes)

    stats = import_data(session, restaurants_path, dishes_path)

    assert _count(session, Restaurant) == 120
    assert _count(session, Dish) == 3000
    assert stats["dishes"]["created"] == 0
    assert stats["dishes"]["updated"] == 3000
    updated = session.get(Dish, "D0001")
    assert updated.name == "Updated Dosa"
    assert updated.price == dishes[0]["price"]


def test_import_preserves_allergens_and_relationships(session):
    import_data(
        session,
        DEFAULT_DATA_DIR / "restaurants.json",
        DEFAULT_DATA_DIR / "dishes.json",
    )
    dishes = json.loads(
        (DEFAULT_DATA_DIR / "dishes.json").read_text(encoding="utf-8")
    )

    dish = session.get(Dish, dishes[2]["id"])
    assert dish.allergens == dishes[2]["allergens"]
    assert dish.restaurant.id == dishes[2]["restaurant_id"]
    assert (
        session.scalar(
            select(func.count())
            .select_from(Dish)
            .where(Dish.restaurant_id == "R001")
        )
        == 25
    )


def test_import_rolls_back_on_orphan_dish(session, tmp_path):
    import_data(
        session,
        DEFAULT_DATA_DIR / "restaurants.json",
        DEFAULT_DATA_DIR / "dishes.json",
    )

    dishes = json.loads(
        (DEFAULT_DATA_DIR / "dishes.json").read_text(encoding="utf-8")
    )
    orphan = dict(dishes[0])
    orphan["id"] = "D9999"
    orphan["restaurant_id"] = "R9999"
    dishes_path = tmp_path / "dishes.json"
    _write_json(dishes_path, dishes + [orphan])

    with pytest.raises(ValueError, match="unknown restaurant"):
        import_data(
            session,
            DEFAULT_DATA_DIR / "restaurants.json",
            dishes_path,
        )

    assert _count(session, Restaurant) == 120
    assert _count(session, Dish) == 3000
    assert session.get(Dish, "D9999") is None