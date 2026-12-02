import os
import requests

b = os.environ["BASE_URL"].rstrip("/")
s = requests.Session()

r = s.get(f"{b}/images/json", params={"all": "true"}, timeout=10)
if r.status_code != 200:
    raise RuntimeError(f"images/json failed {r.status_code}: {r.text[:200]}")
items = r.json()
if not isinstance(items, list):
    raise RuntimeError(f"images/json returned {type(items).__name__}: {items!r}")

img = None
for i in items:
    for t in i.get("RepoTags") or []:
        if t and "<none>" not in t and any(k in t.lower() for k in ("busybox", "alpine", "ubuntu", "debian", "ubi")):
            img = t
            break
    if img:
        break
if not img:
    p = s.post(f"{b}/images/create", params={"fromImage": "busybox", "tag": "latest"}, timeout=30)
    if p.status_code not in (200, 201):
        raise RuntimeError(f"image pull failed {p.status_code}: {p.text[:200]}")
    img = "busybox:latest"

c = s.post(f"{b}/containers/create", json={"Image": img, "Cmd": ["sh", "-c", "sleep 60"]}, timeout=10)
if c.status_code not in (200, 201):
    raise RuntimeError(f"create failed {c.status_code}: {c.text[:200]}")
j = c.json()
cid = j.get("Id") or j.get("ID")
if not cid:
    raise RuntimeError(f"create response missing Id: keys={list(j)}")

st = s.post(f"{b}/containers/{cid}/start", timeout=10)
if st.status_code not in (200, 204, 304):
    raise RuntimeError(f"start failed {st.status_code}: {st.text[:200]}")

t = s.get(f"{b}/containers/{cid}/top", timeout=10)
if t.status_code != 200:
    raise RuntimeError(f"top failed {t.status_code}: {t.text[:200]}")
j = t.json()
if not isinstance(j, dict) or "Titles" not in j:
    raise RuntimeError(f"top response missing Titles: keys={list(j) if isinstance(j, dict) else type(j).__name__}")

titles = j["Titles"]
assert titles == ["PID", "USER", "TIME", "COMMAND"], f"bug present: got Titles={titles!r}, expected ['PID', 'USER', 'TIME', 'COMMAND']"