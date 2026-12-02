import os, requests

B = os.environ["BASE_URL"].rstrip("/")
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"], "Accept": "application/json"}

def jget(path, params=None):
    r = requests.get(B + path, headers=H, params=params, timeout=10)
    try:
        return r, r.json()
    except Exception:
        raise RuntimeError(f"{path} status={r.status_code}, body={r.text[:200]!r}")

def vals(o, k):
    if isinstance(o, dict):
        for a, b in o.items():
            if a == k:
                yield b
            yield from vals(b, k)
    elif isinstance(o, list):
        for v in o:
            yield from vals(v, k)

r, data = jget("/shipments", {"sortfield": "t.rowid", "sortorder": "ASC", "limit": "100"})
ships = data if isinstance(data, list) else next((data.get(k) for k in ("shipments", "data") if isinstance(data.get(k), list)), None)
if not isinstance(ships, list):
    raise RuntimeError(f"/shipments status={r.status_code}, keys={list(data) if isinstance(data, dict) else type(data).__name__}")

checked = False
for s in ships:
    if not isinstance(s, dict):
        continue
    sid = s.get("id") or s.get("rowid") or s.get("fk_shipment")
    if sid is None:
        continue
    _, d = jget(f"/shipments/{sid}")
    lines = d.get("lines") if isinstance(d, dict) else None
    if not isinstance(lines, list):
        continue
    for ln in lines:
        for batch in vals(ln, "detail_batch"):
            checked = True
            leaks = list(vals(batch, "db"))
            assert not leaks, f"bug present: shipment {sid} leaks db info in detail_batch: {leaks[0]!r}"
if not checked:
    raise RuntimeError(f"no shipment line with detail_batch found; first keys={list(ships[0]) if ships and isinstance(ships[0], dict) else type(ships).__name__}")