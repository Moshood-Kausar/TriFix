import os
import requests

base = os.environ["BASE_URL"]
resp = requests.get(base + "/v2/alpha/MK", timeout=5)
if resp.status_code != 200:
    raise RuntimeError(f"GET /v2/alpha/MK failed: status={resp.status_code}, body={resp.text[:200]!r}")

data = resp.json()
if "name" not in data:
    raise RuntimeError(f"missing 'name' field; keys present: {sorted(data.keys())}")

got = data["name"]
expected = "North Macedonia"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"