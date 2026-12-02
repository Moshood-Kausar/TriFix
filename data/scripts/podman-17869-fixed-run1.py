import os, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
s = requests.Session()
def refs(x): v = x.get("RepoTags") or x.get("Names") or []; return v if isinstance(v, list) else [v]
def js(r, p): return r.json()

imgs = None
for p in ("/libpod/images/json", "/images/json"):
    r = s.get(base + p, params={"all": "true"}, timeout=5)
    if r.status_code != 200: continue
    d = js(r, p)
    if not isinstance(d, list): raise RuntimeError(f"images list at {p} was {type(d).__name__}, keys={list(d)[:20] if isinstance(d, dict) else 'n/a'}"); imgs = d; break
if imgs is None or not imgs: raise RuntimeError(f"no usable images; last_status={r.status_code}")
img = next((i for i in imgs if any(k in str(t).lower() for k in ("busybox", "alpine", "ubuntu", "fedora", "centos", "debian") for t in refs(i))), imgs[0])
image = (refs(img) or [img.get("Id")])[0]
cmd = ["sh", "-c", "sleep 60"] if any(k in str(t).lower() for k in ("busybox", "alpine", "ubuntu", "fedora", "centos", "debian") for t in refs(img)) else ["sleep", "60"]
body = {"Image": image, "image": image, "Cmd": cmd, "command": cmd}

cid = None
for p in ("/containers/create", "/libpod/containers/create"):
    r = s.post(base + p, json=body, timeout=5)
    if r.status_code not in (200, 201): continue
    d = js(r, p); cid = d.get("Id") or d.get("ID")
    if cid: break
else: raise RuntimeError(f"could not create container using image={image!r}; last_status={r.status_code}")

for p in (f"/containers/{cid}/start", f"/libpod/containers/{cid}/start"):
    r = s.post(base + p, timeout=5)
    if r.status_code in (204, 304): break
else: raise RuntimeError(f"could not start container {cid!r}; last_status={r.status_code}")

stats = None
for p in (f"/containers/{cid}/stats", f"/libpod/containers/{cid}/stats"):
    r = s.get(base + p, params={"stream": "false", "one-shot": "true"}, timeout=5)
    if r.status_code != 200: continue
    stats = js(r, p)
    if isinstance(stats, list):
        if len(stats) != 1 or not isinstance(stats[0], dict): raise RuntimeError(f"stats at {p} had unexpected list shape: len={len(stats)}"); stats = stats[0]
    if isinstance(stats, dict): break
    raise RuntimeError(f"stats at {p} was {type(stats).__name__}")
else: raise RuntimeError(f"no stats endpoint worked for {cid!r}; last_status={r.status_code}")

assert stats.get("id") == cid, f"bug present: got id={stats.get('id')!r}, expected {cid!r}; keys={list(stats)[:20]}"