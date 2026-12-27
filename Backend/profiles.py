from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import User
from schemas import ProfileUpdate, UserResponse, user_response

router = APIRouter(tags=["profile"])


def apply_profile_update(user: User, payload: ProfileUpdate, db: Session) -> User:
    data = payload.model_dump(exclude_unset=True)

    if data.get("name") is not None:
        user.name = data["name"]
    if data.get("address") is not None:
        user.address = data["address"]
    elif data.get("address_line") is not None:
        user.address = data["address_line"]
    if data.get("city") is not None:
        user.city = data["city"]
    if data.get("diet") is not None:
        user.diet = data["diet"]
    if data.get("allergens") is not None:
        user.allergens = data["allergens"]
    if payload.budget is not None:
        user.default_budget = payload.budget

    db.commit()
    db.refresh(user)
    return user


@router.get("/api/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    return user_response(user)


@router.patch("/api/me", response_model=UserResponse)
def update_me(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    return user_response(apply_profile_update(user, payload, db))