import os, uuid, requests

b = os.environ["BASE_URL"].rstrip("/")
s = requests.Session()
req = lambda m, p, **kw: s.request(m, b + p, timeout=5, **kw)

name = "bugvol-" + uuid.uuid4().hex[:8]
statuses = []
for p in ("/volumes/create", "/libpod/volumes/create"):
    r = req("POST", p, json={"Name": name})
    statuses.append((p, r.status_code))
    if r.status_code != 404:
        break
else:
    raise RuntimeError(f"volume create endpoint missing: {statuses}")
if r.status_code not in (200, 201):
    raise RuntimeError(f"volume create failed: status={r.status_code}, body={r.text[:200]!r}")
vol = r.json()
volname = vol.get("Name") or vol.get("name")
if not volname:
    raise RuntimeError(f"volume create JSON keys: {list(vol) if isinstance(vol, dict) else type(vol).__name__}")

statuses = []
for p in ("/system/df", "/libpod/system/df"):
    r = req("GET", p)
    statuses.append((p, r.status_code))
    if r.status_code != 404:
        break
else:
    raise RuntimeError(f"system df endpoint missing: {statuses}")
if r.status_code != 200:
    raise RuntimeError(f"system df failed: status={r.status_code}, body={r.text[:200]!r}")
data = r.json()
vols = data.get("Volumes")
if vols is None:
    raise RuntimeError(f"system df JSON keys: {list(data) if isinstance(data, dict) else type(data).__name__}")
m = next((v for v in vols if v.get("Name") == volname), None)
if m is None:
    raise RuntimeError(f"volume {volname!r} not found; names={[v.get('Name') for v in vols]}")
ref = m.get("UsageData", {}).get("RefCount")
assert ref == 0, f"bug present: got RefCount {ref!r}, expected 0 for unused volume"