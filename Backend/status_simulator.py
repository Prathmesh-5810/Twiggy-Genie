import os
import threading

from sqlalchemy import update

from database import SessionLocal, engine
from models import Order

STATUS_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
STOPPED_STATUSES = {"CANCELLED", "DELIVERED"}


def next_status(current: str) -> str | None:
    if current in STOPPED_STATUSES:
        return None
    if current in STATUS_FLOW:
        idx = STATUS_FLOW.index(current)
        return STATUS_FLOW[idx + 1] if idx + 1 < len(STATUS_FLOW) else None
    return None


def advance_one(order_id: int, db=None) -> bool:
    """Advance a single order one step using a conditional update. Returns True if advanced."""
    close = db is None
    if db is None:
        db = SessionLocal()
    try:
        order = db.get(Order, order_id)
        if order is None:
            return False
        nxt = next_status(order.status)
        if nxt is None:
            return False
        result = db.execute(
            update(Order)
            .where(Order.id == order_id, Order.status == order.status)
            .values(status=nxt)
        )
        if result.rowcount != 1:
            db.rollback()
            return False
        db.commit()
        return True
    finally:
        if close:
            db.close()


def _tick() -> None:
    db = SessionLocal()
    try:
        orders = db.query(Order).filter(Order.status.notin_(STOPPED_STATUSES)).order_by(Order.id).all()
        for o in orders:
            advance_one(o.id)
    finally:
        db.close()


def _runner(interval: float, stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        try:
            _tick()
        except Exception:
            pass
        stop_event.wait(interval)


class StatusSimulator:
    def __init__(self, interval: float | None = None, enabled: bool | None = None) -> None:
        self.interval = interval if interval is not None else float(os.environ.get("STATUS_SIMULATOR_INTERVAL", "30"))
        self.enabled = enabled if enabled is not None else os.environ.get("STATUS_SIMULATOR_ENABLED", "0") == "1"
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.enabled or self.thread is not None:
            return
        self.thread = threading.Thread(target=_runner, args=(self.interval, self.stop_event), daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
            self.thread = None