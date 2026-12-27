import json, threading, urllib.request, urllib.error

BASE = "http://127.0.0.1:8000"

def call(method, path, body=None, token=None):
    req = urllib.request.Request(BASE + path, method=method,
        data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()

passed = 0
for run in range(1, 21):
    _, t = call("POST", "/api/eval/token", {"diet": "veg", "allergens": [],
                "city": "Bengaluru", "budget": 1000})
    token = t["token"]
    _, dishes = call("GET", "/api/dishes?veg=true&city=Bengaluru")
    for d in dishes:
        status, _ = call("POST", "/api/cart/items",
                         {"dish_id": d["id"], "quantity": 1}, token)
        if status in (200, 201):
            break
    else:
        raise SystemExit("Could not add any dish (restaurants closed?)")
    status, preview = call("POST", "/api/orders/preview", {}, token)
    if status not in (200, 201):
        raise SystemExit(f"Preview failed: {status} {preview}")

    barrier, results = threading.Barrier(2), []
    def place():
        barrier.wait()
        status, body = call("POST", "/api/orders/place",
            {"confirmation_id": preview["confirmation_id"]}, token)
        results.append(status)
        if status != 200:
            print("  run", run, "non-200 body:", status, body[:300])
    threads = [threading.Thread(target=place) for _ in range(2)]
    for x in threads: x.start()
    for x in threads: x.join()

    _, orders = call("GET", "/api/orders", token=token)
    ok = (len(results) == 2 and sorted(results)[1] == 409
          and sorted(results)[0] in (200, 201) and len(orders) == 1)
    passed += ok
    print(run, sorted(results), "orders:", len(orders), "PASS" if ok else "FAIL")
print(f"{passed}/20 passed")
