import math
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
SPEED_KMPH = 25.0
CITY_ETA_MINUTES = 20


def _parse_hhmm(value: str) -> tuple[int, int]:
    hours, minutes = value.strip().split(":")
    return int(hours), int(minutes)


def _minutes_in_day(hours: int, minutes: int) -> int:
    return hours * 60 + minutes


def is_open_now(
    open_hours: str,
    is_open: bool,
    now: datetime | None = None,
) -> bool:
    if not is_open:
        return False
    try:
        start_text, end_text = open_hours.split("-", 1)
        start = _minutes_in_day(*_parse_hhmm(start_text))
        end = _minutes_in_day(*_parse_hhmm(end_text))
    except (ValueError, AttributeError):
        return False

    current = now or datetime.now(IST)
    current_minutes = current.hour * 60 + current.minute

    if start == end:
        return True
    if start < end:
        return start <= current_minutes < end
    return current_minutes >= start or current_minutes < end


def haversine_km(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:
    radius = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(a))


def compute_eta(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
) -> dict[str, float | int | None]:
    if user_lat is not None and user_lng is not None:
        distance = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
        travel_minutes = math.ceil(distance / SPEED_KMPH * 60)
        label = "precise"
    else:
        distance = None
        travel_minutes = CITY_ETA_MINUTES
        label = "city-level"

    return {
        "distance_km": round(distance, 2) if distance is not None else None,
        "travel_minutes": int(travel_minutes),
        "eta_minutes": int(prep_minutes) + int(travel_minutes),
        "eta_label": label,
    }