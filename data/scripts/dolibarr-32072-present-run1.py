import os, requests
base = os.environ["BASE_URL"].rstrip("/")
s = requests.Session(); s.headers.update({os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]})

def j(r):
    try:return r.json()
    except Exception:raise RuntimeError(f"non-JSON status={r.status_code}, body={r.text[:200]!r}")

def items(x):
    if isinstance(x, list): return x
    if isinstance(x, dict):
        for k in ("shipments", "thirdparties", "data", "result", "items"):
            if isinstance(x.get(k), list): return x[k]
        raise RuntimeError(f"unexpected list shape keys={list(x)}")
    raise RuntimeError(f"unexpected list shape type={type(x).__name__}")

def pick_id(x):
    if isinstance(x, dict):
        for k in ("id", "rowid"):
            if x.get(k) is not None: return x[k]
        for k in ("shipment", "data", "result"):
            y = x.get(k)
            if isinstance(y, dict):
                z = pick_id(y)
                if z is not None: return z

tr = s.get(f"{base}/thirdparties", params={"limit": 1})
if tr.status_code != 200: raise RuntimeError(f"GET /thirdparties failed status={tr.status_code}, body={tr.text[:200]!r}")
third = items(j(tr))
if not third: raise RuntimeError(f"no thirdparties; keys={list(j(tr)) if isinstance(j(tr), dict) else type(j(tr)).__name__}")
tid = pick_id(third[0])
cr = s.post(f"{base}/shipments", json={"socid": tid, "fk_soc": tid, "thirdparty_id": tid})
if cr.status_code not in (200, 201): raise RuntimeError(f"POST /shipments failed status={cr.status_code}, body={cr.text[:200]!r}")
sid = pick_id(j(cr)) or cr.headers.get("Location", "").rstrip("/").split("/")[-1]
if not sid: raise RuntimeError(f"could not determine shipment id; headers={dict(cr.headers)}")
obj = j(s.get(f"{base}/shipments/{sid}"))
ao = obj.get("array_options") if isinstance(obj, dict) else None
if not isinstance(ao, dict) or not ao: raise RuntimeError(f"shipment {sid} missing non-empty array_options; keys={list(obj) if isinstance(obj, dict) else type(obj).__name__}")
k, old = next(iter(ao.items()))
new = (not old) if isinstance(old, bool) else (int(old) + 1 if isinstance(old, (int, float)) or (isinstance(old, str) and old.strip().isdigit()) else ("2099-12-31" if str(old) != "2099-12-31" else "2099-12-30"))
pr = s.put(f"{base}/shipments/{sid}", json={"array_options": {k: new}})
if pr.status_code not in (200, 201): raise RuntimeError(f"PUT /shipments/{sid} failed status={pr.status_code}, body={pr.text[:200]!r}")
got = j(s.get(f"{base}/shipments/{sid}")); got_val = got.get("array_options", {}).get(k); assert str(got_val) == str(new), f"bug present: got {got_val!r}, expected {new!r} for array_options[{k!r}]"