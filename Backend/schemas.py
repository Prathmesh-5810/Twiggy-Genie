import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from models import User

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
CITIES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
CANONICAL_ALLERGENS = ("dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut")

DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "eggs": "eggetarian",
    "nonveg": "nonveg",
    "nonvegetarian": "nonveg",
}

def _compact(value: str) -> str:
    return re.sub(r"[\s_-]+", "", value.strip().lower())


CITY_ALIASES = {_compact(city): city for city in CITIES}
CITY_ALIASES["bangalore"] = "Bengaluru"
CITY_ALIASES["bombay"] = "Mumbai"


def normalize_diet(value: str) -> str:
    diet = DIET_ALIASES.get(_compact(value))
    if diet is None:
        raise ValueError("diet must be one of: veg, jain, eggetarian, nonveg")
    return diet


def normalize_city(value: str) -> str:
    city = CITY_ALIASES.get(_compact(value))
    if city is None:
        raise ValueError(f"city must be one of: {', '.join(CITIES)}")
    return city


def normalize_allergen(value: str) -> str | None:
    key = re.sub(r"\s+", "_", value.strip().lower()).replace("-", "_")
    if key in {"", "none", "nil"}:
        return None

    aliases = {
        "peanut": "peanut",
        "peanuts": "peanut",
        "tree_nut": "tree_nut",
        "treenut": "tree_nut",
        "tree_nuts": "tree_nut",
        "nuts": "tree_nut",
        "dairy": "dairy",
        "milk": "dairy",
        "soy": "soy",
        "soybeans": "soy",
        "shellfish": "shellfish",
        "crustaceans": "shellfish",
        "egg": "egg",
        "eggs": "egg",
        "gluten": "gluten",
        "wheat": "gluten",
    }
    canonical = aliases.get(key)
    if canonical is None and key not in CANONICAL_ALLERGENS:
        raise ValueError(f"unknown allergen: {value}")
    return canonical


def normalize_allergens(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        allergen = normalize_allergen(value)
        if allergen is not None and allergen not in result:
            result.append(allergen)
    return result


def _first(*values: object) -> object | None:
    for value in values:
        if value is not None:
            return value
    return None


class _ProfileFields(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    address_line: str | None = Field(default=None, max_length=500)
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=1)
    default_budget: int | None = Field(default=None, ge=1)

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value

    @field_validator("address", "address_line")
    @classmethod
    def _clean_address(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("diet")
    @classmethod
    def _validate_diet(cls, value: str | None) -> str | None:
        return normalize_diet(value) if value is not None else None

    @field_validator("city")
    @classmethod
    def _validate_city(cls, value: str | None) -> str | None:
        return normalize_city(value) if value is not None else None

    @field_validator("allergens")
    @classmethod
    def _validate_allergens(cls, value: list[str] | None) -> list[str] | None:
        return normalize_allergens(value) if value is not None else None

    @model_validator(mode="after")
    def _resolve_budget(self) -> "_ProfileFields":
        if (
            self.budget is not None
            and self.default_budget is not None
            and self.budget != self.default_budget
        ):
            raise ValueError("budget and default_budget must match when both are provided")
        if self.budget is None:
            self.budget = self.default_budget
        elif self.default_budget is None:
            self.default_budget = self.budget
        return self


class RegisterRequest(_ProfileFields):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    profile: _ProfileFields | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EvalTokenRequest(_ProfileFields):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    address: str
    address_line: str
    city: str
    diet: Diet
    allergens: list[str]
    default_budget: int
    budget: int
    lat: float | None
    lng: float | None
    created_at: datetime


class AuthResponse(BaseModel):
    token: str
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class EvalTokenResponse(BaseModel):
    token: str


ProfileUpdate = _ProfileFields


def build_profile(payload: RegisterRequest) -> _ProfileFields:
    profile = payload.profile

    def pick(*values: object) -> object | None:
        return _first(*values)

    return _ProfileFields(
        **{
            "name": pick(payload.name, profile.name if profile else None),
            "address": pick(
                payload.address,
                payload.address_line,
                profile.address if profile else None,
                profile.address_line if profile else None,
            ),
            "city": pick(payload.city, profile.city if profile else None),
            "diet": pick(payload.diet, profile.diet if profile else None),
            "allergens": pick(
                payload.allergens,
                profile.allergens if profile else None,
            ),
            "budget": pick(
                payload.budget,
                payload.default_budget,
                profile.budget if profile else None,
                profile.default_budget if profile else None,
            ),
        },
    )


def user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email or "",
        address=user.address,
        address_line=user.address,
        city=user.city,
        diet=user.diet,
        allergens=user.allergens,
        default_budget=user.default_budget,
        budget=user.default_budget,
        lat=user.lat,
        lng=user.lng,
        created_at=user.created_at,
    )


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    open_now: bool
    distance_km: float | None = None
    travel_minutes: int | None = None
    eta_minutes: int | None = None
    eta_label: str | None = None


class DishOut(BaseModel):
    id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    cuisine: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    distance_km: float | None = None
    travel_minutes: int | None = None
    eta_minutes: int | None = None
    eta_label: str | None = None


class CartItemOut(BaseModel):
    id: int
    dish_id: str
    dish_name: str
    restaurant_id: str
    price: int
    quantity: int
    subtotal: int
    allowed: bool = True


class CartResponse(BaseModel):
    id: int | None = None
    user_id: int
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartItemOut] = []
    subtotal: int = 0
    total: int = 0
    budget: int | None = None
    over_budget: bool = False


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0)


class OrderItemOut(BaseModel):
    id: int
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: float


class OrderOut(BaseModel):
    id: int
    user_id: int
    status: str
    total_amount: float
    address: str
    created_at: datetime
    items: list[OrderItemOut] = []


class OrderPreviewRequest(BaseModel):
    address: str | None = None
    high_value_confirmed: bool = False


class OrderPreviewResponse(BaseModel):
    confirmation_id: int
    total: float
    eta_minutes: int | None = None
    expires_at: datetime


class OrderPlaceRequest(BaseModel):
    confirmation_id: int
    high_value_confirmed: bool = False


class ChatMessageRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class ChatConfirmRequest(BaseModel):
    confirmation_id: int
    high_value_confirmed: bool = False