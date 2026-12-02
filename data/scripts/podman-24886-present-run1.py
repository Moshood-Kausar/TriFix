import os, requests

b = os.environ["BASE_URL"].rstrip("/")
s = requests.Session()

img_paths = ["/v4.9.4/libpod/images/json", "/libpod/images/json", "/v4.9.4/images/json", "/images/json"]
tried, raw = [], None
for p in img_paths:
    r = s.get(b + p, params={"all": "true"}, timeout=5)
    tried.append((p, r.status_code))
    if r.status_code == 200:
        raw = r.json()
        break

imgs = raw.get("Images") or raw.get("images") if isinstance(raw, dict) else raw
if not isinstance(imgs, list) or not imgs:
    raise RuntimeError(f"no usable image list; tried={tried}, keys={sorted(raw.keys()) if isinstance(raw, dict) else None}")

ref = None
for o in imgs:
    if isinstance(o, dict):
        for k in ("RepoTags", "RepoDigests", "Names", "Id", "ID"):
            v = o.get(k)
            if isinstance(v, list) and v:
                v = v[0]
            if isinstance(v, str) and v and "<none>" not in v:
                ref = v
                break
    if ref:
        break
if not ref:
    raise RuntimeError(f"no usable image ref; keys={sorted(imgs[0].keys()) if isinstance(imgs[0], dict) else type(imgs[0]).__name__}")

body = {"image": ref, "command": ["/bin/bash"], "r_limits": [{"type": "memlock", "soft": -1, "hard": -1}]}
create_paths = ["/v4.9.4/libpod/containers/create", "/libpod/containers/create", "/v4.9.4/containers/create", "/containers/create"]
triedc, rr = [], None
for p in create_paths:
    x = s.post(b + p, json=body, timeout=5)
    triedc.append((p, x.status_code))
    if x.status_code != 404:
        rr = x
        break
if rr is None:
    raise RuntimeError(f"no create endpoint; tried={triedc}")

assert rr.status_code < 400, f"bug present: got status {rr.status_code}, body={rr.text[:200]!r}"