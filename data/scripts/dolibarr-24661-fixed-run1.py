import os, requests

BASE = os.environ["BASE_URL"].rstrip("/")
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def req(m, p, **kw):
    r = requests.request(m, BASE + p, headers=H, timeout=10, **kw)
    try:
        j = r.json()
    except Exception:
        j = None
    return r, j

def get_id(j):
    if isinstance(j, int) or (isinstance(j, str) and j.isdigit()):
        return int(j)
    if isinstance(j, dict) and "id" in j and str(j["id"]).isdigit():
        return int(j["id"])
    raise RuntimeError(f"unexpected create response: type={type(j).__name__}, keys={list(j) if isinstance(j, dict) else j!r}")

def walk(x):
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v)

r, j = req("POST", "/thirdparties", json={"name": "API bug repro"})
if r.status_code not in (200, 201):
    raise RuntimeError(f"/thirdparties create failed: status={r.status_code}, body_keys={list(j) if isinstance(j, dict) else type(j).__name__}")
tid = get_id(j)

r, j = req("POST", "/contracts", json={"socid": tid})
if r.status_code not in (200, 201):
    raise RuntimeError(f"/contracts create failed: status={r.status_code}, body_keys={list(j) if isinstance(j, dict) else type(j).__name__}")
cid = get_id(j)

body = {"desc": "API bug repro", "qty": 1, "subprice": 0, "tva_tx": 0,
        "date_start": "2024-01-01", "date_start_real": "2024-01-01",
        "date_end": "2024-12-31", "date_end_real": "2024-12-31"}
r, j = req("POST", f"/contracts/{cid}/lines", json=body)
if r.status_code not in (200, 201):
    raise RuntimeError(f"/contracts/{cid}/lines create failed: status={r.status_code}, body_keys={list(j) if isinstance(j, dict) else type(j).__name__}")

r, j = req("GET", f"/contracts/{cid}")
if r.status_code != 200:
    raise RuntimeError(f"/contracts/{cid} fetch failed: status={r.status_code}, body_keys={list(j) if isinstance(j, dict) else type(j).__name__}")

need = ("date_start", "date_start_real", "date_end", "date_end_real")
lines = [d for d in walk(j) if any(k in d for k in need) or "desc" in d or "fk_product" in d]
if not lines:
    raise RuntimeError(f"/contracts/{cid} had no line-like objects; top_keys={list(j) if isinstance(j, dict) else type(j).__name__}")

assert any(all(d.get(k) is not None for k in need) for d in lines), (
    f"bug present: line date fields missing/null, found "
    f"{[(d.get('desc'), {k: d.get(k) for k in need}) for d in lines]}"
)