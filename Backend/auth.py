import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import User
from schemas import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    RegisterRequest,
    build_profile,
    user_response,
)
from security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
eval_router = APIRouter(prefix="/api/eval", tags=["eval"])


def _auth_response(user: User) -> AuthResponse:
    token = create_access_token(user.id, user.email or "")
    return AuthResponse(
        token=token,
        access_token=token,
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user_response(user),
    )


def register_user(payload: RegisterRequest, db: Session) -> AuthResponse:
    email = str(payload.email).lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    try:
        profile = build_profile(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    user = User(
        email=email,
        name=profile.name
        or email.split("@")[0].replace("_", " ").title()
        or "User",
        password_hash=hash_password(payload.password),
        address=profile.address or "",
        city=profile.city or "Bengaluru",
        diet=profile.diet or "veg",
        allergens=profile.allergens or [],
        default_budget=profile.budget if profile.budget is not None else 500,
        lat=payload.lat,
        lng=payload.lng,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _auth_response(user)


def login_user(payload: LoginRequest, db: Session) -> AuthResponse:
    email = str(payload.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash or ""):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return _auth_response(user)


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    return register_user(payload, db)


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> AuthResponse:
    return login_user(payload, db)


@eval_router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(
    payload: EvalTokenRequest | None = None,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    data = payload or EvalTokenRequest()
    city = data.city or "Bengaluru"
    user = User(
        email=f"eval+{uuid.uuid4().hex}@example.com",
        name="Eval User",
        password_hash=hash_password(secrets.token_urlsafe(32)),
        address=(
            data.address
            if data.address is not None
            else f"{city} centre"
        ),
        city=city,
        diet=data.diet or "veg",
        allergens=data.allergens or [],
        default_budget=data.budget if data.budget is not None else 500,
        lat=data.lat,
        lng=data.lng,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email or "")
    return EvalTokenResponse(token=token)