import os, json, requests
base = os.environ["BASE_URL"].rstrip("/")
req = lambda m, p, **k: requests.request(m, base + p, timeout=5, **k)
objid = lambda o: o.get("Id") or o.get("ID") or o.get("id")

prefix = None
for pr in ("", "/libpod"):
    r = req("GET", f"{pr}/containers/json", params={"all": "true"}); 
    if r.status_code == 404: continue
    if r.status_code != 200: raise RuntimeError(f"{pr}/containers/json failed: status={r.status_code}, body={r.text[:200]!r}")
    containers = r.json()
    if not isinstance(containers, list): raise RuntimeError(f"{pr}/containers/json not list: type={type(containers).__name__}")
    prefix = pr; break
if prefix is None: raise RuntimeError("no containers/json endpoint returned 200")
cid = next((objid(c) for c in containers if "running" in str(c.get("State", "")).lower() or "up" in str(c.get("Status", "")).lower()), None)
if not cid:
    alt = "/libpod" if prefix == "" else ""
    for pr in (prefix, alt):
        r = req("GET", f"{pr}/images/json"); 
        if r.status_code == 404: continue
        if r.status_code != 200: raise RuntimeError(f"{pr}/images/json failed: status={r.status_code}, body={r.text[:200]!r}")
        imgs = r.json()
        if not isinstance(imgs, list) or not imgs: continue
        img = next((i for i in imgs if i.get("RepoTags") or i.get("Names")), imgs[0]); name = (img.get("RepoTags") or img.get("Names") or [objid(img)])[0]
        r = req("POST", f"{pr}/containers/create", params={"name": f"bugstats-{os.getpid()}"}, json={"Image": name, "Cmd": ["sleep", "60"]})
        if r.status_code not in (200, 201): raise RuntimeError(f"{pr}/containers/create failed: status={r.status_code}, body={r.text[:200]!r}")
        cid = objid(r.json())
        if not cid: raise RuntimeError(f"{pr}/containers/create response missing id; keys={list(r.json().keys())!r}")
        r = req("POST", f"{pr}/containers/{cid}/start")
        if r.status_code not in (204, 304): raise RuntimeError(f"{pr}/containers/{cid}/start failed: status={r.status_code}, body={r.text[:200]!r}")
        prefix = pr; break
if not cid: raise RuntimeError("no running container and no image to create one")
alt = "/libpod" if prefix == "" else ""; data = None
for pr in (prefix, alt):
    r = req("GET", f"{pr}/containers/{cid}/stats", stream=True); 
    if r.status_code == 404: continue
    if r.status_code != 200: raise RuntimeError(f"{pr}/containers/{cid}/stats failed: status={r.status_code}, body={r.text[:200]!r}")
    line = next((ln for ln in r.iter_lines(decode_unicode=True) if ln), None)
    if not line: raise RuntimeError("stats response had no JSON payload")
    data = json.loads(line)
    if not isinstance(data, dict): raise RuntimeError(f"stats payload not object: type={type(data).__name__}")
    break
if data is None: raise RuntimeError("stats endpoint unavailable on both API prefixes")
assert data.get("id") == cid, f"bug present: got id={data.get('id')!r}, Id={data.get('Id')!r}, expected {cid!r}; keys={sorted(data.keys())!r}"