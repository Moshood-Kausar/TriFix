import os, time, requests

base = os.environ["BASE_URL"]
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def req(method, path, **kw):
    return requests.request(method, base + path, headers=headers, timeout=10, **kw)

r = req("GET", "/thirdparties?limit=1")
if r.status_code != 200:
    raise RuntimeError(f"GET /thirdparties?limit=1 -> {r.status_code}, body={r.text[:200]!r}")
tps = r.json()
if not isinstance(tps, list):
    raise RuntimeError(f"GET /thirdparties?limit=1 returned {type(tps).__name__}, keys={list(tps) if isinstance(tps, dict) else 'n/a'}")
if tps:
    tp_id = tps[0].get("id") or tps[0].get("rowid")
else:
    c = req("POST", "/thirdparties", json={"name": "API bug test", "supplier": 1, "client": 0})
    if c.status_code not in (200, 201):
        raise RuntimeError(f"POST /thirdparties -> {c.status_code}, body={c.text[:200]!r}")
    tp = c.json()
    tp_id = tp.get("id") or tp.get("rowid")
    if not tp_id:
        raise RuntimeError(f"POST /thirdparties response missing id keys={list(tp) if isinstance(tp, dict) else type(tp).__name__}")
o = req("POST", "/supplierorders", json={"socid": tp_id, "date": int(time.time()), "date_commande": int(time.time())})
if o.status_code not in (200, 201):
    raise RuntimeError(f"POST /supplierorders -> {o.status_code}, body={o.text[:200]!r}")
order = o.json()
oid = order.get("id") or order.get("rowid")
if not oid:
    raise RuntimeError(f"POST /supplierorders response missing id keys={list(order) if isinstance(order, dict) else type(order).__name__}")
p = req("POST", f"/supplierorders/{oid}/lines", json={"desc": "bug-line", "qty": 1, "subprice": 10, "tva_tx": 0})
assert p.status_code in (200, 201), f"bug present: POST /supplierorders/{oid}/lines returned {p.status_code}, body={p.text[:200]!r}"