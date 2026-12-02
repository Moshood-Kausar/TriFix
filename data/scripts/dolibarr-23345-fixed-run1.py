import os, requests

base = os.environ["BASE_URL"].rstrip("/")
h = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"], "Accept": "application/json"}

def get(path, params=None):
    r = requests.get(base + path, headers=h, params=params, timeout=10)
    if r.status_code in (401, 403):
        raise RuntimeError(f"auth failed {path}: status={r.status_code} body={r.text[:200]!r}")
    if r.status_code != 200:
        raise RuntimeError(f"{path} status={r.status_code} body={r.text[:200]!r}")
    try:
        return r.json()
    except Exception:
        raise RuntimeError(f"{path} non-JSON: body={r.text[:200]!r}")

def items(d):
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for k in ("shipments", "data"):
            if isinstance(d.get(k), list):
                return d[k]
    raise RuntimeError(f"/shipments unexpected shape: type={type(d).__name__}, keys={list(d) if isinstance(d, dict) else None}")

ctx = ""
def scan(o):
    if isinstance(o, dict):
        if "db" in o:
            assert "db" not in o, f"bug present in {ctx}: db={o['db']!r}"
        for v in o.values():
            scan(v)
    elif isinstance(o, list):
        for v in o:
            scan(v)

seen, ids = set(), []
for p in range(3):
    data = get("/shipments", {"sortfield": "t.rowid", "sortorder": "ASC", "limit": 100, "page": p})
    ctx = f"/shipments?page={p}"
    scan(data)
    for x in items(data):
        if isinstance(x, dict):
            for k in ("id", "rowid", "shipmentid", "expeditionid", "fk_expedition"):
                v = x.get(k)
                if isinstance(v, int) or (isinstance(v, str) and v.isdigit()):
                    n = int(v)
                    if n not in seen:
                        seen.add(n)
                        ids.append(n)
                    break

for sid in ids[:40]:
    ctx = f"/shipments/{sid}"
    scan(get(f"/shipments/{sid}"))