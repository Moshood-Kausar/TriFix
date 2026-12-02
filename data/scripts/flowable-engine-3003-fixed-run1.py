import os, json, requests

base = os.environ["BASE_URL"].rstrip("/")
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])

def items(j):
    if isinstance(j, list): return j
    if isinstance(j, dict):
        for k in ("data", "content", "deployments", "results", "appDefinitions", "items", "resources"):
            v = j.get(k)
            if isinstance(v, list): return v
        raise RuntimeError(f"unexpected JSON shape; keys={list(j)}")
    raise RuntimeError(f"unexpected response type: {type(j).__name__}")

def fetch(method, url, **kw):
    r = getattr(requests, method)(url, auth=auth, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"{method.upper()} {url} failed: status={r.status_code}, body={r.text[:200]}")
    return r.json(), r

def find_form(dep_id):
    j, r = fetch("get", f"{base}/app-repository/deployments/{dep_id}/resources")
    for o in items(j):
        if isinstance(o, dict) and any(isinstance(v, str) and v.endswith(".form") for v in o.values()):
            if "mediaType" not in o:
                raise RuntimeError(f"form resource missing mediaType; keys={list(o)}")
            return o
    raise RuntimeError(f"no .form resource found; status={r.status_code}, keys={list(j) if isinstance(j, dict) else type(j).__name__}")

deps, _ = fetch("get", f"{base}/app-repository/deployments", params={"size": 1000})
res = next((find_form(d["id"]) for d in items(deps) if isinstance(d, dict) and d.get("id")), None)
if res is None:
    payload = json.dumps({"id": "probe", "name": "probe", "key": "probe"}).encode()
    r = requests.post(f"{base}/app-repository/deployments", auth=auth,
                      files={"file": ("probe.form", payload, "application/json")})
    if r.status_code >= 400:
        raise RuntimeError(f"deploy failed: status={r.status_code}, body={r.text[:200]}")
    j = r.json()
    dep_id = (j.get("id") or j.get("deploymentId")) if isinstance(j, dict) else None
    if not dep_id: dep_id = r.headers.get("Location", "").rstrip("/").split("/")[-1]
    if not dep_id: raise RuntimeError(f"deployment response missing id; status={r.status_code}, keys={list(j) if isinstance(j, dict) else type(j).__name__}")
    res = find_form(dep_id)

got = res["mediaType"]
assert got == "application/json", f"bug present: got {got!r}, expected 'application/json'"