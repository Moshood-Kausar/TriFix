import os, io, zipfile, requests

B = os.environ["BASE_URL"]
A = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])

def lst(x):
    if isinstance(x, list):
        return x
    if isinstance(x, dict):
        for k in ("data", "content", "items", "result"):
            if isinstance(x.get(k), list):
                return x[k]
        raise RuntimeError(f"Expected list JSON, got keys {list(x)}")
    raise RuntimeError(f"Expected list JSON, got {type(x)}")

res = dep = None
for start in range(0, 1000, 100):
    r = requests.get(B + f"/app-repository/deployments?size=100&start={start}", auth=A, timeout=10)
    if r.status_code != 200: raise RuntimeError(f"deployments {r.status_code}: {r.text[:120]}")
    ds = lst(r.json())
    if not ds: break
    for d in ds:
        dep = d.get("id") or d.get("deploymentId")
        if not dep: raise RuntimeError(f"deployment keys: {list(d)}")
        r = requests.get(B + f"/app-repository/deployments/{dep}/resources", auth=A, timeout=10)
        if r.status_code != 200: raise RuntimeError(f"resources {dep} {r.status_code}: {r.text[:120]}")
        for x in lst(r.json()):
            n = str(x.get("resourceName") or x.get("name") or "")
            if n.endswith(".form"): res = x; break
        if res: break
    if res: break

if not res:
    app = b'{"key":"repro","name":"repro","description":"repro","version":1,"theme":"flowable","stencilSetId":"app"}'
    form = b'{"key":"demo","name":"demo","fields":[]}'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z: z.writestr("repro.app", app); z.writestr("demo.form", form)
    r = requests.post(B + "/app-repository/deployments", auth=A, timeout=10, files={"file": ("repro.zip", buf.getvalue(), "application/zip")})
    if r.status_code not in (200, 201): raise RuntimeError(f"create deployment {r.status_code}: {r.text[:200]}")
    body = r.json(); dep = body.get("id") or body.get("deploymentId")
    if not dep: raise RuntimeError(f"deployment response keys: {list(body)}")
    r = requests.get(B + f"/app-repository/deployments/{dep}/resources", auth=A, timeout=10)
    if r.status_code != 200: raise RuntimeError(f"resources {dep} {r.status_code}: {r.text[:120]}")
    for x in lst(r.json()):
        n = str(x.get("resourceName") or x.get("name") or "")
        if n.endswith(".form"): res = x; break
    if not res: raise RuntimeError(f"no .form in resources; keys: {list(lst(r.json())[0]) if lst(r.json()) else 'empty'}")

if "mediaType" not in res: raise RuntimeError(f"resource keys: {list(res)}")
assert res["mediaType"] == "application/json", f"bug present: got {res['mediaType']!r}, expected 'application/json' for {res.get('resourceName') or res.get('name')}"