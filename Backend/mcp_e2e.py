import asyncio, json, urllib.request
import httpx2
from mcp.client.streamable_http import streamable_http_client
from mcp.client.session import ClientSession

BASE = "http://127.0.0.1:8000"


def http(method, path, body=None, token=None):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, method=method, data=data, headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


results = []


def check(name, cond, detail=""):
    results.append((name, cond, detail))
    print(("PASS" if cond else "FAIL"), name, detail)


st, t = http("POST", "/api/eval/token", {"diet": "veg", "budget": 1000})
check("eval token ok", st == 200, str(st))
token = t["token"]

st, body = http("GET", "/api/cart", token=None)
check("missing token rejected", st == 401, str(st))

st, t1 = http("POST", "/api/eval/token", {"diet": "veg", "budget": 500})
t1 = t1["token"]
st, dishes = http("GET", "/api/dishes?veg=true&city=Bengaluru", token=t1)
dish = next(d for d in dishes if d["restaurant_id"] == dishes[0]["restaurant_id"])
http("POST", "/api/cart/items", {"dish_id": dish["id"], "quantity": 1}, t1)
st, prev = http("POST", "/api/orders/preview", {"address": "addr"}, t1)
cid = prev["confirmation_id"]
st, placed = http("POST", "/api/orders/place", {"confirmation_id": cid}, t1)
oid = placed["id"]

st, t2 = http("POST", "/api/eval/token", {"diet": "veg", "budget": 500})
t2 = t2["token"]
st, body = http("GET", f"/api/orders/{oid}", token=t2)
check("other user track rejected", st == 404, f"{st} {body}")
st, body = http("POST", f"/api/orders/{oid}/cancel", None, token=t2)
check("other user cancel rejected", st == 404, f"{st} {body}")


def _load(res):
    raw = res.content[0].text if res.content else "[]"
    try:
        data = json.loads(raw)
    except Exception:
        return raw
    return data


async def main(token):
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http_client:
        async with streamable_http_client(BASE + "/mcp", http_client=http_client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = [t.name for t in tools.tools]
                check("mcp tools listed", set(names) == {
                    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
                    "preview_order", "place_order", "track_order", "cancel_order"
                }, str(names))

                res = await session.call_tool("search_restaurants", {"city": "Bengaluru", "veg": True})
                check("search_restaurants", not res.is_error, str(res.content)[:200])
                data = _load(res)
                restaurants = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
                check("search returns restaurants", len(restaurants) > 0, str(len(restaurants)))
                rest = restaurants[0]

                res = await session.call_tool("get_menu", {"restaurant_id": rest["id"]})
                check("get_menu", not res.is_error, str(res.content)[:200])
                data = _load(res)
                menu = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
                dish = next((d for d in menu if d.get("restaurant_id") == rest["id"]), None)
                check("menu has dish", dish is not None, str(len(menu)))

                res = await session.call_tool("add_to_cart", {"dish_id": dish["id"], "quantity": 1})
                check("mcp add_to_cart", not res.is_error, str(res.content)[:200])

                res = await session.call_tool("view_cart", {})
                check("mcp view_cart", not res.is_error, str(res.content)[:200])
                cart = _load(res)
                items = cart.get("items", []) if isinstance(cart, dict) else []
                check("cart has item", len(items) >= 1, str(cart)[:200])

                res = await session.call_tool("preview_order", {"address": "addr"})
                check("mcp preview_order", not res.is_error, str(res.content)[:300])
                prev = _load(res)
                cid = prev.get("confirmation_id") if isinstance(prev, dict) else None
                check("preview has confirmation_id", cid is not None, str(prev))

                res = await session.call_tool("place_order", {"confirmation_id": cid})
                check("mcp place_order", not res.is_error, str(res.content)[:300])
                placed = _load(res)
                oid = placed.get("id") if isinstance(placed, dict) else None
                check("place returns order", oid is not None and placed.get("status") == "PLACED", str(placed))

                res = await session.call_tool("track_order", {"order_id": oid})
                check("mcp track_order", not res.is_error, str(res.content)[:200])
                tracked = _load(res)
                check("track returns order id", tracked.get("id") == oid if isinstance(tracked, dict) else False, str(tracked))

                res = await session.call_tool("cancel_order", {"order_id": oid})
                check("mcp cancel_order", not res.is_error, str(res.content)[:300])
                cancelled = _load(res)
                check("cancel sets CANCELLED", cancelled.get("status") == "CANCELLED" if isinstance(cancelled, dict) else False, str(cancelled))

    print("\nSUMMARY", sum(1 for _, c, _ in results if c), "/", len(results), "passed")
    for n, c, d in results:
        if not c:
            print("  FAILED:", n, d)


asyncio.run(main(token))
