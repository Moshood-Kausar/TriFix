import os, requests

base = os.environ["BASE_URL"].rstrip("/")

def req(path, **kw):
    return requests.get(base + path, timeout=5, **kw)

r = req("/libpod/containers/json")
if r.status_code != 200:
    raise RuntimeError(f"/libpod/containers/json -> {r.status_code}, body={r.text[:200]!r}")
try:
    containers = r.json()
except Exception:
    raise RuntimeError(f"/libpod/containers/json non-JSON status={r.status_code}, body={r.text[:200]!r}")
if not containers:
    raise RuntimeError(f"no containers found; status={r.status_code}, body={r.text[:200]!r}")

c = next((x for x in containers if x.get("State") == "running" or "running" in x.get("Status", "").lower()), containers[0])
cid = c.get("Id") or c.get("id") or (c.get("Names") or [None])[0]
if not cid:
    raise RuntimeError(f"container missing Id/Names, keys={list(c.keys())}")

r = req(f"/libpod/containers/{cid}/stats", params={"stream": "false"})
if r.status_code != 200:
    raise RuntimeError(f"/libpod/containers/{cid}/stats -> {r.status_code}, body={r.text[:200]!r}")
try:
    data = r.json()
except Exception:
    raise RuntimeError(f"stats non-JSON status={r.status_code}, body={r.text[:200]!r}")
if not isinstance(data, dict):
    raise RuntimeError(f"stats JSON type={type(data).__name__}, keys={list(data) if hasattr(data, 'keys') else None}")

assert "id" in data, f"bug present: keys={list(data.keys())}, Id={data.get('Id')!r}, id={data.get('id')!r}"