import argparse
import json
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from database import SessionLocal, init_db
from models import Dish, Restaurant

DEFAULT_DATA_DIR = BACKEND_DIR.parent / "twiggy_genie_v1"


def _read_json(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array")
    for index, item in enumerate(data):
        if not isinstance(item, dict) or not item.get("id"):
            raise ValueError(f"{path}: item at index {index} is missing a valid id")
    return data


def _upsert(
    session: Session,
    model: type,
    data: dict[str, Any],
) -> tuple[object, str]:
    record = session.get(model, data["id"])
    if record is None:
        record = model(**data)
        session.add(record)
        return record, "created"

    for key, value in data.items():
        setattr(record, key, value)
    return record, "updated"


def _upsert_dish(session: Session, data: dict[str, Any], stats: dict[str, dict[str, int]]) -> None:
    if session.get(Restaurant, data["restaurant_id"]) is None:
        raise ValueError(
            f"Dish {data['id']} references unknown restaurant {data['restaurant_id']}"
        )

    _, action = _upsert(session, Dish, data)
    stats["dishes"][action] += 1


def import_data(
    session: Session,
    restaurants_path: Path,
    dishes_path: Path,
) -> dict[str, dict[str, int]]:
    restaurants = _read_json(restaurants_path)
    dishes = _read_json(dishes_path)
    stats = {
        "restaurants": {"created": 0, "updated": 0},
        "dishes": {"created": 0, "updated": 0},
    }

    try:
        for item in restaurants:
            _, action = _upsert(session, Restaurant, item)
            stats["restaurants"][action] += 1
        session.flush()

        for item in dishes:
            _upsert_dish(session, item, stats)

        session.commit()
    except Exception:
        session.rollback()
        raise

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import Twiggy Genie restaurants and dishes into SQLite.",
    )
    parser.add_argument(
        "--restaurants",
        type=Path,
        default=DEFAULT_DATA_DIR / "restaurants.json",
    )
    parser.add_argument(
        "--dishes",
        type=Path,
        default=DEFAULT_DATA_DIR / "dishes.json",
    )
    args = parser.parse_args()

    init_db()

    with SessionLocal() as session:
        stats = import_data(session, args.restaurants, args.dishes)

    print(
        "Restaurants: "
        f"{stats['restaurants']['created']} created, "
        f"{stats['restaurants']['updated']} updated"
    )
    print(
        "Dishes: "
        f"{stats['dishes']['created']} created, "
        f"{stats['dishes']['updated']} updated"
    )


if __name__ == "__main__":
    main()