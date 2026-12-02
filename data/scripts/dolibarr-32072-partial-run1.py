import os, requests
B = os.environ["BASE_URL"].rstrip("/")
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def req(m, p, **k):
    r = requests.request(m, B + p, headers=H, timeout=10, **k)
    if r.status_code not in (200, 201, 204):
        raise RuntimeError(f"{m} {p} status {r.status_code}: {r.text[:200]!r}")
    return None if r.status_code == 204 else r.json()

def first_id(p):
    j = req("GET", p)
    if not isinstance(j, list):
        raise RuntimeError(f"{p} expected list, got {type(j)}, keys={list(j) if isinstance(j, dict) else None}")
    if not j:
        return None
    if not isinstance(j[0], dict) or "id" not in j[0]:
        raise RuntimeError(f"{p} unexpected payload: first={j[0]!r}")
    return int(j[0]["id"])

def create(p, body, what):
    j = req("POST", p, json=body)
    if isinstance(j, int):
        return j
    if isinstance(j, dict) and "id" in j:
        return int(j["id"])
    raise RuntimeError(f"{what} create missing id; type={type(j)}, keys={list(j) if isinstance(j, dict) else None}")

wid = first_id("/warehouses?limit=1") or create("/warehouses", {"label": "api-test-warehouse", "ref": "API_TEST_WAREHOUSE", "status": 1}, "warehouse")
tid = first_id("/thirdparties?limit=1") or create("/thirdparties", {"name": "api-test-thirdparty", "client": 1}, "thirdparty")
sid = None; errs = []
try:
    sid = create("/shipments", {"socid": tid, "warehouse_id": wid}, "shipment")
except Exception as e:
    errs.append(f"direct:{e}")
if sid is None:
    oid = first_id("/orders?limit=1")
    if oid is not None:
        try:
            sid = create(f"/shipments/createfromorder/{oid}", {"warehouse_id": wid}, "shipment")
        except Exception as e:
            errs.append(f"fromorder:{e}")
if sid is None: raise RuntimeError("; ".join(errs) or "could not create shipment")
resp = req("GET", f"/shipments/{sid}")
opts = resp.get("array_options") if isinstance(resp, dict) else None
if not isinstance(opts, dict) or not opts:
    raise RuntimeError(f"shipment has no array_options to test; keys={list(resp) if isinstance(resp, dict) else type(resp)}, opts={opts}")
k = next(iter(opts)); new = f"updated-{sid}"
req("PUT", f"/shipments/{sid}", json={"array_options": {k: new}})
resp = req("GET", f"/shipments/{sid}"); got = ((resp.get("array_options") or {}) if isinstance(resp, dict) else {}).get(k)
assert got == new, f"bug present: got {got!r}, expected {new!r}"