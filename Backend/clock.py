from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def get_clock() -> datetime:
    return datetime.now(IST)
