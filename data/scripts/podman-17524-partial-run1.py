import os, uuid, requests

BASE = os.environ["BASE_URL"].rstrip("/")

def req(m, p, **kw):
    r = requests.request(m, BASE + p, **kw)
    if r.status_code // 100 != 2:
        raise RuntimeError(f"{m} {p} -> HTTP {r.status_code}, body={r.text[:200]!r}")
    return r

def j(r):
    try:
        return r.json()
    except Exception:
        raise RuntimeError(f"{r.request.method} {r.request.url} -> HTTP {r.status_code}, body={r.text[:200]!r}")

def make():
    def create(payload, name):
        data = j(req("POST", "/containers/create", params={"name": name}, json=payload))
        cid = data.get("Id") or data.get("ID")
        if not cid:
            raise RuntimeError(f"create response missing Id; keys={list(data.keys())}")
        req("POST", f"/containers/{cid}/start")
        return cid
    try:
        return create({"Rootfs": "/", "rootfs": "/", "Cmd": ["/bin/sleep", "60"], "Entrypoint": []}, "topbug-" + uuid.uuid4().hex[:8])
    except Exception:
        pull = requests.post(BASE + "/images/create", params={"fromImage": "docker.io/library/alpine", "tag": "latest"}, stream=True)
        if pull.status_code // 100 != 2:
            raise RuntimeError(f"POST /images/create -> HTTP {pull.status_code}, body={pull.text[:200]!r}")
        for _ in pull.iter_lines():
            pass
        return create({"Image": "docker.io/library/alpine:latest", "Cmd": ["/bin/sh", "-c", "sleep 60"], "Entrypoint": []}, "topbug-" + uuid.uuid4().hex[:8])

containers = j(req("GET", "/containers/json", params={"all": "true"}))
if not isinstance(containers, list):
    raise RuntimeError(f"GET /containers/json returned {type(containers).__name__}; keys={list(containers.keys()) if isinstance(containers, dict) else 'n/a'}")
if containers:
    c = next((x for x in containers if str(x.get("State") or x.get("Status") or "").lower().startswith(("run", "up"))), containers[0])
    cid = c.get("Id") or c.get("ID")
    if not cid:
        raise RuntimeError(f"container listing missing Id; keys={list(c.keys())}")
    if not str(c.get("State") or c.get("Status") or "").lower().startswith(("run", "up")):
        req("POST", f"/containers/{cid}/start")
else:
    cid = make()

data = j(req("GET", f"/containers/{cid}/top"))
if not isinstance(data, dict):
    raise RuntimeError(f"top response not object: type={type(data).__name__}")
got = data.get("Titles")
if got is None:
    raise RuntimeError(f"top response missing Titles; keys={list(data.keys())}")
assert got == ["PID", "USER", "TIME", "COMMAND"], f"bug present: got {got!r}, expected ['PID', 'USER', 'TIME', 'COMMAND']"