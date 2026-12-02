import os, time, requests

B = os.environ["BASE_URL"]
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def j(r):
    try:
        return r.json()
    except Exception:
        raise RuntimeError(f"HTTP {r.status_code} {r.url}: {r.text[:200]}")

def pick_id(x):
    if isinstance(x, int) or (isinstance(x, str) and x.isdigit()):
        return int(x)
    if isinstance(x, dict):
        for k in ("id", "rowid"):
            v = x.get(k)
            if isinstance(v, int) or (isinstance(v, str) and v.isdigit()):
                return int(v)

def has(x, v):
    if isinstance(x, dict): return any(has(vv, v) for vv in x.values())
    if isinstance(x, list): return any(has(vv, v) for vv in x)
    return x == v

tp = j(requests.post(B + "/thirdparties", headers=H, json={"name": "API bug supplier", "supplier": 1, "client": 0}))
tid = pick_id(tp)
if tid is None: raise RuntimeError(f"thirdparty create response shape={tp!r}")

marker = f"bug-line-{int(time.time() * 1000)}"
payload = {"socid": tid, "date": int(time.time()), "lines": [{"desc": marker, "qty": 1, "subprice": 9.99, "tva_tx": 0, "product_type": 0}]}
r = requests.post(B + "/supplierorders", headers=H, json=payload)
assert r.ok, f"bug present: POST /supplierorders HTTP {r.status_code}: {r.text[:200]}"
oid = pick_id(j(r))
if oid is None: raise RuntimeError(f"supplierorder create response shape={j(r)!r}")

order = j(requests.get(f"{B}/supplierorders/{oid}", headers=H))
if isinstance(order, dict) and "data" in order: order = order["data"]
assert has(order, marker), f"bug present: imported line {marker!r} missing; keys={list(order) if isinstance(order, dict) else type(order)}"