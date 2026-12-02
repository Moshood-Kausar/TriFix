import os, time, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"], "Accept": "application/json"}

def req(method, path, **kw):
    return requests.request(method, base + path, headers=headers, timeout=10, **kw)

def has_value(obj, needle):
    if isinstance(obj, dict):
        return any(has_value(v, needle) for v in obj.values())
    if isinstance(obj, list):
        return any(has_value(v, needle) for v in obj)
    return obj == needle

marker = "line-" + uuid.uuid4().hex[:8]
body = {"socid": 1, "fk_soc": 1, "date": int(time.time()), "date_commande": int(time.time()),
        "lines": [{"desc": marker, "label": marker, "qty": 1, "subprice": 12.34, "tva_tx": 0, "product_type": 0}]}

r = req("POST", "/supplierorders", json=body)
if r.status_code == 404:
    raise RuntimeError(f"/supplierorders POST missing: {r.status_code}")
assert r.status_code in (200, 201), f"bug present: create supplier order returned {r.status_code}, body={r.text[:200]}"

j = r.json()
oid = j.get("id") or j.get("rowid") if isinstance(j, dict) else None
if not oid:
    loc = r.headers.get("Location", "").rstrip("/").split("/")[-1]
    if loc.isdigit():
        oid = int(loc)
if not oid:
    raise RuntimeError(f"create response missing id; keys={list(j) if isinstance(j, dict) else type(j).__name__}")

lr = req("GET", f"/supplierorders/{oid}/lines")
if lr.status_code == 404:
    raise RuntimeError(f"/supplierorders/{{id}}/lines missing: {lr.status_code}, body={lr.text[:120]}")
assert lr.status_code == 200, f"bug present: lines GET returned {lr.status_code}, body={lr.text[:200]}"
try:
    lines = lr.json()
except ValueError:
    raise RuntimeError(f"unexpected non-JSON lines response: {lr.text[:200]}")
assert has_value(lines, marker), f"bug present: posted line {marker!r} not found in lines response {lines!r}"