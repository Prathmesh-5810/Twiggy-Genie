# PROGRESS.md - Twiggy Genie Backend

## Completed Stages

### Cart & Orders APIs
- Cart service (`cart.py`, `services.py`) implemented and tested
- Orders: preview, place, track, cancel (REST + MCP)
- Status simulator (`status_simulator.py`), off by default via env
- Alembic clean; backups: `twiggy_genie.db.pre-cart.bak`, `twiggy_genie.db.pre-orders.bak`, `twiggy_genie.db.pre-migration.bak`

### Race Condition Fix
- `services.py` `place_order_service`: removed `conf.used`/`conf.expires_at` pre-checks before conditional `UPDATE ... WHERE used=False`
- Loser gets `409 {"detail":"Confirmation already used or expired"}`
- `race_test.py` 20/20 PASS x3

### Chatbot (OpenAI Responses API)
- `config.py`, `.env`, `.gitignore`, `requirements.txt` (openai)
- `chat_service.py`, `schemas.py`, `chat.py`, `main.py` wiring
- `tests/test_chat.py` rewritten; 52 tests pass total

### MCP Server
- `mcp_server.py`: official MCP SDK, Streamable HTTP at `/mcp`, 8 tools
- JWT bearer auth; user from token only
- `mcp` added to `requirements.txt`

## Test Results
- Full suite: 52 passed, 0 failed
- MCP E2E: 20/20 checks passed (search -> cancel end-to-end)
- Race test: 20/20 PASS x3

## How to Run
- Server: `cd Backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000`
- Tests: `cd Backend && pytest`
- MCP endpoint: `http://127.0.0.1:8000/mcp`

## Open Issues
- None blocking; Vite proxy in Frontend not yet created (out of scope)
