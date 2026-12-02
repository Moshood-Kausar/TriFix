import os, uuid, requests

B = os.environ["BASE_URL"]
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
T = uuid.uuid4().hex[:8]

def rq(m, p, **kw):
    return requests.request(m, B + p, headers=H, timeout=10, **kw)

def get_id(r, what):
    try:
        obj = r.json()
    except Exception:
        raise RuntimeError(f"{what} bad json status={r.status_code}, body={r.text[:200]}")
    if isinstance(obj, int):
        return obj
    if isinstance(obj, dict):
        for k in ("id", "rowid"):
            if obj.get(k) is not None:
                return obj[k]
    raise RuntimeError(f"{what} response missing id; status={r.status_code}, body={r.text[:200]}")

r = rq("POST", "/thirdparties", json={"name": f"API bug repro {T}", "client": 1})
if r.status_code not in (200, 201):
    raise RuntimeError(f"/thirdparties failed status={r.status_code}, body={r.text[:200]}")
tid = get_id(r, "/thirdparties")

r = rq("POST", "/contracts", json={"socid": tid})
if r.status_code not in (200, 201):
    raise RuntimeError(f"/contracts failed status={r.status_code}, body={r.text[:200]}")
cid = get_id(r, "/contracts")

s, e = 1735689600, 1767225600
body = {"desc": f"API bug repro {T}", "date_start": s, "date_start_real": s,
        "date_end": e, "date_end_real": e, "qty": 1, "subprice": 1, "tva_tx": 0}
r = rq("POST", f"/contracts/{cid}/lines", json=body)
if r.status_code not in (200, 201):
    raise RuntimeError(f"POST /contracts/{cid}/lines failed status={r.status_code}, body={r.text[:200]}")

r = rq("GET", f"/contracts/{cid}/lines")
if r.status_code != 200:
    raise RuntimeError(f"GET /contracts/{cid}/lines status={r.status_code}, body={r.text[:200]}")
d = r.json()
lines = d if isinstance(d, list) else (d.get("lines") if isinstance(d, dict) and "lines" in d else d.get("data") if isinstance(d, dict) and "data" in d else None)
if not isinstance(lines, list):
    raise RuntimeError(f"unexpected lines response keys={sorted(d) if isinstance(d, dict) else type(d).__name__}, body={r.text[:200]}")
line = next((x for x in lines if isinstance(x, dict)), None)
if not line:
    raise RuntimeError(f"lines present but no dict item; type={type(lines[0]).__name__ if lines else 'empty'}")
missing = [k for k in ("date_start", "date_start_real", "date_end", "date_end_real") if k not in line or line[k] is None]
assert not missing, f"bug present: got keys={sorted(line)}, missing={missing}"