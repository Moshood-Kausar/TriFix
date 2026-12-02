import os, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
name = "bug" + uuid.uuid4().hex
r = requests.post(f"{base}/v1.41/volumes/create", json={"Name": name})
if r.status_code not in (200, 201):
    raise RuntimeError(f"volume create failed: status={r.status_code}, body={r.text[:200]}")
try:
    vol = r.json()
except Exception as e:
    raise RuntimeError(f"volume create non-JSON: status={r.status_code}, body={r.text[:200]}") from e
actual = vol.get("Name")
if not actual:
    raise RuntimeError(f"volume create missing Name: keys={list(vol.keys())}")

r = requests.get(f"{base}/v1.41/system/df")
if r.status_code != 200:
    raise RuntimeError(f"system df failed: status={r.status_code}, body={r.text[:200]}")
try:
    data = r.json()
except Exception as e:
    raise RuntimeError(f"system df non-JSON: status={r.status_code}, body={r.text[:200]}") from e
vols = data.get("Volumes")
if not isinstance(vols, list):
    raise RuntimeError(f"system df missing Volumes: keys={list(data.keys())}")
match = [v for v in vols if v.get("Name") == actual]
if not match:
    raise RuntimeError(f"volume {actual!r} not found; volumes={[v.get('Name') for v in vols]}")
got = match[0].get("UsageData", {}).get("RefCount")
assert got == 0, f"bug present: got RefCount={got!r} for unused volume {actual!r}, expected 0"