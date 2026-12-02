import os, requests
b = os.environ["BASE_URL"].rstrip("/")
s = requests.Session()

lr = s.get(b + "/containers/json", params={"all": "true"})
if lr.status_code != 200:
    raise RuntimeError(f"containers/json failed HTTP {lr.status_code}: {lr.text[:200]}")
containers = lr.json()
cid = None
cleanup = False

for c in containers:
    cid = c.get("Id") or c.get("ID")
    if not cid:
        continue
    if c.get("State") == "running":
        break
    sr = s.post(f"{b}/containers/{cid}/start")
    if sr.status_code in (204, 304):
        break
    cid = None

if not cid:
    for ref in ("alpine:latest", "busybox:latest"):
        s.post(b + "/images/create", params={"fromImage": ref.split(":")[0], "tag": "latest"})
        cr = s.post(b + "/containers/create", json={"Image": ref, "Cmd": ["/bin/sh", "-c", "sleep 60"]})
        if cr.status_code in (200, 201):
            cid = cr.json().get("Id") or cr.json().get("ID")
            sr = s.post(f"{b}/containers/{cid}/start")
            if sr.status_code in (204, 304):
                cleanup = True
                break
            s.delete(f"{b}/containers/{cid}", params={"force": "true"})
            cid = None
    if not cid:
        raise RuntimeError(f"could not create a container, last create HTTP {cr.status_code}: {cr.text[:200]}")

try:
    tr = s.get(f"{b}/containers/{cid}/top", headers={"Content-Type": "application/json"})
    if tr.status_code != 200:
        raise RuntimeError(f"top failed HTTP {tr.status_code}: {tr.text[:200]}")
    data = tr.json()
    got = data.get("Titles")
    if got is None:
        raise RuntimeError(f"top response missing Titles, keys={list(data.keys())}")
    assert got == ["PID", "USER", "TIME", "COMMAND"], \
        f"bug present: got {got!r}, expected ['PID', 'USER', 'TIME', 'COMMAND']"
finally:
    if cleanup:
        s.delete(f"{b}/containers/{cid}", params={"force": "true"})