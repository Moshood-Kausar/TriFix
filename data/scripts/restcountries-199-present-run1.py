import os
import requests

base = os.environ["BASE_URL"]
url = base + "/v2/alpha/MK"

r = requests.get(url, timeout=5)
if r.status_code != 200:
    raise RuntimeError(f"unexpected status {r.status_code}, body starts {r.text[:200]!r}")

data = r.json()
if not isinstance(data, dict):
    raise RuntimeError(f"expected JSON object, got {type(data).__name__}")

if "name" not in data:
    raise RuntimeError(f"missing 'name' field; keys={sorted(data.keys())}")

got = data["name"]
expected = "Republic of North Macedonia"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"