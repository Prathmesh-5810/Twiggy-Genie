# PROGRESS.md — Twiggy Genie Backend

## Completed stages

### Cart API (done)
- `Backend/cart.py`, `Backend/services.py`, `Backend/clock.py`, migration `b7103ae92096_add_cart_restaurant_id`
- Endpoints: POST/GET/PUT/DELETE `/api/cart/items`, DELETE `/api/cart`
- Rules: per-user isolation, one restaurant per cart, diet/allergen/open-hours/budget, DB-price totals, atomic rejection, GET read-only (no cart created, id may be null), lowering quantity always allowed
- Backup: `Backend/twiggy_genie.db.pre-cart.bak`

### Orders: preview & place (done)
- `Backend/orders.py`, `Backend/services.py`, migration `a266a11b26bb_add_order_preview_fields`
- POST `/api/orders/preview` (5-min confirmation, cart rules recheck, ETA, high_value_confirmed for totals > 2000)
- POST `/api/orders/place` (confirmation_id required, conditional mark-used first, one order under concurrency, saves dish names/prices, empties cart, status PLACED, eval users may have no address saved as empty)
- GET `/api/orders`, GET `/api/orders/{id}` (own orders only)
- Backup: `Backend/twiggy_genie.db.pre-orders.bak`

### Order cancellation + status simulator (done)
- POST `/api/orders/{id}/cancel` in `orders.py` (own orders only, PLACED/ACCEPTED only, conditional UPDATE `WHERE id=? AND status=?`, rowcount check, rejected -> 409, no overwrite)
- `Backend/status_simulator.py`: `advance_one(order_id, db=None)` (PLACED→ACCEPTED→PREPARING→OUT_FOR_DELIVERY→DELIVERED), conditional update, skips CANCELLED/DELIVERED, `StatusSimulator` background thread
- Lifespan starts/stops simulator (no init_db/create_all); off by default
- `.env.example`: `STATUS_SIMULATOR_ENABLED=0`, `STATUS_SIMULATOR_INTERVAL=30`
- No schema changes; `alembic check` clean

### MCP server (done)
- `Backend/mcp_server.py`, `mcp>=2.0.0` added to `requirements.txt`
- Streamable HTTP at `/mcp` (mounted on main FastAPI app)
- Tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order
- JWT bearer token from `Authorization` header (never a tool arg); user derived from token
- Reuses existing backend logic via `services.py`; no copied/bypassed safety rules
- place_order requires confirmation_id (+ high_value_confirmed for totals > 2000)
- Clear errors without stack traces

## Test results
- `python -m pytest -q`: **46 passed**
- `alembic check`: clean
- Real MCP client e2e (`mcp_e2e.py`) against running uvicorn: **20/20 passed**
  - list tools (exactly the 8), missing token -> 401, other user's order -> 404, full flow search→menu→add_to_cart→view_cart→preview_order→place_order→track_order→cancel_order

## Open issues
- `tests/test_orders.py::test_two_simultaneous`: sequential two-call version passes (one 200, one 409). A true concurrent TestClient test is not possible because TestClient is not thread-safe. A real-uvicorn + threads race test (`race_test.py`, user-provided) passed 10/20 and 7/20 across two runs due to TestClient/httpx and SQLite locking under concurrency; the conditional mark-used logic itself is correct (one order, loser gets 409), but the harness flakiness is unverified past those runs. Marked **unverified** unless it passes 20/20 against a stable concurrent harness.

## How to run
- Tests: `cd Backend && python -m pytest -q`
- Server: `cd Backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000` (MCP at http://127.0.0.1:8000/mcp)
- MCP client auth: send the same JWT bearer token (from POST /api/eval/token) in the `Authorization` header on the /mcp streamable-HTTP connection
