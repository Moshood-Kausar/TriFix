import os, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
name = "bugvol_" + uuid.uuid4().hex[:8]

r = requests.post(base + "/volumes/create", json={"Name": name}, timeout=5)
if r.status_code not in (200, 201):
    raise RuntimeError(f"volume create failed: {r.status_code} {r.text[:200]}")

r = requests.get(base + "/system/df", timeout=5)
if r.status_code != 200:
    raise RuntimeError(f"/system/df missing: {r.status_code} {r.text[:200]}")

try:
    data = r.json()
except Exception as e:
    raise RuntimeError(f"bad JSON from /system/df: {r.status_code} {r.text[:200]}") from e

vols = data.get("Volumes")
if not isinstance(vols, list):
    raise RuntimeError(f"missing Volumes; top-level keys={list(data.keys())}")

vol = next((v for v in vols if v.get("Name") == name), None)
if vol is None:
    raise RuntimeError(f"created volume not listed; volume names={[v.get('Name') for v in vols[:5]]}")

ud = vol.get("UsageData")
if not isinstance(ud, dict) or "RefCount" not in ud:
    raise RuntimeError(f"missing UsageData.RefCount; volume keys={list(vol.keys())}")

got = ud["RefCount"]
assert got == 0, f"bug present: got RefCount={got!r} for unused volume, expected 0"