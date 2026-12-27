import json
import os
import tempfile
from types import SimpleNamespace

os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.gettempdir(), "twiggy_test_chat.db")

from fastapi.testclient import TestClient  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402

import chat  # noqa: E402
import chat_service  # noqa: E402
from database import SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
from models import Base, Dish, Restaurant, User, Order, OrderConfirmation  # noqa: E402
from security import create_access_token  # noqa: E402


def _seed(db):
    from sqlalchemy import delete

    Base.metadata.create_all(bind=engine)
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(delete(table))
    db.commit()
    db.add(Restaurant(
        id="R001", name="Veg Place", city="Bengaluru", cuisine="South Indian",
        description="d", lat=13.0, lng=77.6, rating=4.0,
        open_hours="10:00-23:00", is_open=True, price_band=2,
    ))
    db.add(Dish(
        id="D0001", name="Veg Dish", restaurant_id="R001", veg_type="veg",
        jain_friendly=True, spice_level=1, allergens=[], price=100,
        prep_minutes=10, rating=4.0,
    ))
    db.add(User(
        id=1, email="u@example.com", name="U", password_hash="x",
        address="addr", city="Bengaluru", diet="veg", allergens=[],
        default_budget=5000,
    ))
    db.commit()


def _token(user_id=1, email="u@example.com"):
    return create_access_token(user_id, email)


class FakeStream:
    def __init__(self, events):
        self.events = events

    async def __aiter__(self):
        for e in self.events:
            yield e


class FakeClient:
    def __init__(self, scripts):
        self.scripts = scripts
        self.create_call_count = 0
        self.calls = []

    class _Responses:
        def __init__(self, outer):
            self._outer = outer

        async def create(self, **kwargs):
            return await self._outer.create(**kwargs)

    @property
    def responses(self):
        return FakeClient._Responses(self)

    async def create(self, **kwargs):
        self.create_call_count += 1
        self.calls.append(kwargs)
        idx = min(self.create_call_count - 1, len(self.scripts) - 1)
        script = self.scripts[idx]
        if callable(script):
            events = script(kwargs.get("input", []))
        else:
            events = script
        return FakeStream(events)


def _item(call_id, name, arguments="{}"):
    item = SimpleNamespace(type="function_call", call_id=call_id, name=name, arguments=arguments)
    return [
        SimpleNamespace(type="response.output_item.added", item=item),
        SimpleNamespace(type="response.function_call_arguments.done"),
    ]


def _text(text):
    return [SimpleNamespace(type="response.output_text.delta", delta=text)]


def _find_confirmation_id(input_items):
    for it in input_items:
        if it.get("type") == "function_call_output":
            try:
                data = json.loads(it.get("output", "{}"))
            except Exception:
                continue
            if isinstance(data, dict) and data.get("confirmation_id"):
                return data["confirmation_id"]
    return None


def _collect_events(user, user_token, db, client, message, conversation_id="default"):
    import asyncio

    events = []

    async def run():
        async for ev in chat_service.stream_chat(
            user, user_token, db, client, message, conversation_id
        ):
            events.append(ev)

    asyncio.run(run())
    return events


def _orders_count(db):
    return db.query(Order).count()


def _clear_chat_state():
    chat_service._user_confirmations.clear()
    chat_service._preview_totals.clear()
    chat_service._conversation_histories.clear()


def _add_and_preview_scripts():
    return [
        _item("call_1", "add_to_cart", json.dumps({"dish_id": "D0001", "quantity": 1})),
        _item("call_2", "preview_order"),
    ]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_no_order_without_click():
    _clear_chat_state()
    db = SessionLocal()
    try:
        _seed(db)
        user = db.get(User, 1)
        token = _token()
        preview_cid = {}

        def script_place(input_items):
            cid = _find_confirmation_id(input_items)
            preview_cid["cid"] = cid
            return _item("call_3", "place_order", json.dumps({"confirmation_id": cid}))

        client = FakeClient([
            * _add_and_preview_scripts(),
            script_place,
            _text("Please confirm."),
        ])

        events = _collect_events(user, token, db, client, "order the veg dish", "conv1")
        tool_names = [e.get("name") for e in events if e.get("type") == "tool_result"]
        assert "place_order" not in tool_names, tool_names
        assert _orders_count(db) == 0
        text = " ".join(e.get("delta", "") for e in events if e.get("type") == "text")
        assert "Confirm" in text or "confirm" in text, text
    finally:
        db.close()


def test_second_click_above_2000():
    _clear_chat_state()
    db = SessionLocal()
    try:
        _seed(db)
        user = db.get(User, 1)
        token = _token()
        state = {}

        def script_add(input_items):
            return _item("call_1", "add_to_cart", json.dumps({"dish_id": "D0001", "quantity": 21}))

        def script_preview(input_items):
            return _item("call_2", "preview_order", json.dumps({"high_value_confirmed": True}))

        def script_place_no_highval(input_items):
            cid = _find_confirmation_id(input_items)
            state["cid"] = cid
            chat_service.register_confirmation(cid, user.id, False)
            return _item("call_4", "place_order", json.dumps({"confirmation_id": cid}))

        def script_place_highval(input_items):
            cid = _find_confirmation_id(input_items)
            state["cid"] = cid
            chat_service.register_confirmation(cid, user.id, True)
            return _item("call_5", "place_order", json.dumps({"confirmation_id": cid}))

        # Case 1: confirm WITHOUT high value -> blocked (>2000 needs second confirmation)
        client1 = FakeClient([script_add, script_preview, script_place_no_highval, _text("blocked")])
        events1 = _collect_events(user, token, db, client1, "order 21 veg dishes", "c1")
        text1 = " ".join(e.get("delta", "") for e in events1 if e.get("type") == "text")
        assert "confirm" in text1.lower(), text1
        assert _orders_count(db) == 0

        # Case 2: confirm WITH high value -> allowed
        client2 = FakeClient([script_add, script_preview, script_place_highval, _text("placed")])
        events2 = _collect_events(user, token, db, client2, "order 21 veg dishes", "c2")
        tool_names = [e.get("name") for e in events2 if e.get("type") == "tool_result"]
        assert "place_order" in tool_names, tool_names
        assert _orders_count(db) == 1
    finally:
        db.close()


def test_confirm_endpoint():
    _clear_chat_state()
    db = SessionLocal()
    try:
        _seed(db)
        user = db.get(User, 1)
        token = _token()
        db.add(User(
            id=2, email="v@example.com", name="V", password_hash="x",
            address="addr", city="Bengaluru", diet="veg", allergens=[],
            default_budget=5000,
        ))
        db.commit()
        token_b = _token(2, "v@example.com")

        # user A previews
        def script_place(input_items):
            cid = _find_confirmation_id(input_items)
            state = {}
            state["cid"] = cid
            return _item("call_3", "place_order", json.dumps({"confirmation_id": cid}))

        preview_cid = {}

        def script_place_capture(input_items):
            cid = _find_confirmation_id(input_items)
            preview_cid["cid"] = cid
            return _item("call_3", "place_order", json.dumps({"confirmation_id": cid}))

        client = FakeClient([
            * _add_and_preview_scripts(),
            script_place_capture,
            _text("done"),
        ])
        _collect_events(user, token, db, client, "order the veg dish", "conv_confirm")
        cid = preview_cid["cid"]

        cl = TestClient(app)
        # user A confirms own confirmation
        r = cl.post(
            "/api/chat/confirm",
            json={"confirmation_id": cid, "high_value_confirmed": True},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200, r.text
        # user B confirms user A's confirmation -> 404
        r = cl.post(
            "/api/chat/confirm",
            json={"confirmation_id": cid, "high_value_confirmed": True},
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert r.status_code == 404, r.text
    finally:
        db.close()


def test_another_users_confirmation():
    _clear_chat_state()
    db = SessionLocal()
    try:
        _seed(db)
        user_a = db.get(User, 1)
        token_a = _token(1, "u@example.com")
        db.add(User(
            id=2, email="v@example.com", name="V", password_hash="x",
            address="addr", city="Bengaluru", diet="veg", allergens=[],
            default_budget=5000,
        ))
        db.commit()
        token_b = _token(2, "v@example.com")

        preview_cid = {}

        def script_place(input_items):
            cid = _find_confirmation_id(input_items)
            preview_cid["cid"] = cid
            return _item("call_3", "place_order", json.dumps({"confirmation_id": cid}))
        client = FakeClient([
            * _add_and_preview_scripts(),
            script_place,
            _text("done"),
        ])
        _collect_events(user_a, token_a, db, client, "order the veg dish", "conv3")
        cid = preview_cid["cid"]

        # User B tries to place user A's confirmation via the REST API
        cl = TestClient(app)
        r = cl.post(
            "/api/orders/place",
            json={"confirmation_id": cid},
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert r.status_code == 404, r.text
    finally:
        db.close()


def test_tool_call_limit():
    _clear_chat_state()
    db = SessionLocal()
    try:
        _seed(db)
        user = db.get(User, 1)
        token = _token()
        orig = chat_service.MAX_TOOL_CALLS_PER_MESSAGE
        chat_service.MAX_TOOL_CALLS_PER_MESSAGE = 1
        try:
            scripts = [_item(f"call_{i}", "view_cart") for i in range(5)]
            client = FakeClient(scripts)
            events = _collect_events(user, token, db, client, "view cart", "conv4")
            tool_names = [e.get("name") for e in events if e.get("type") == "tool_result"]
            assert len(tool_names) <= 1, tool_names
        finally:
            chat_service.MAX_TOOL_CALLS_PER_MESSAGE = orig
    finally:
        db.close()


def test_missing_key():
    _clear_chat_state()
    db = SessionLocal()
    try:
        _seed(db)
        user = db.get(User, 1)
        token = _token()
        orig_key = chat_service.OPENAI_API_KEY
        chat_service.clear_openai_client_override()
        chat_service.OPENAI_API_KEY = ""
        try:
            client = FakeClient([])
            events = _collect_events(user, token, db, client, "hello", "conv5")
            text = " ".join(e.get("delta", "") for e in events if e.get("type") == "text")
            assert "OpenAI" in text and "configured" in text, text
        finally:
            chat_service.OPENAI_API_KEY = orig_key
    finally:
        db.close()
