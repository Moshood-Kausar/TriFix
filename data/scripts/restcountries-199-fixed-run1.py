import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
url = base + "/v2/alpha/MK"

r = requests.get(url, timeout=10)
if r.status_code != 200:
    raise RuntimeError(f"unexpected status {r.status_code} for {url}, body={r.text[:200]!r}")

try:
    data = r.json()
except Exception as e:
    raise RuntimeError(f"invalid JSON from {url}: {e}; body={r.text[:200]!r}")

if not isinstance(data, dict):
    raise RuntimeError(f"expected object from {url}, got {type(data).__name__}")

if "name" not in data:
    raise RuntimeError(f"missing 'name' in response keys: {sorted(data.keys())}")

got = data["name"]
expected = "North Macedonia"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"