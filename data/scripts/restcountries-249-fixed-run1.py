import os
import requests

base = os.environ["BASE_URL"]
resp = requests.get(base + "/v2/alpha/SZ", timeout=10)
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code}, body starts {resp.text[:200]!r}")

data = resp.json()
if not isinstance(data, dict):
    raise RuntimeError(f"expected object JSON, got {type(data).__name__}: {data!r}")

if "name" not in data:
    raise RuntimeError(f"missing 'name' field; keys present: {sorted(data.keys())}")

got = data["name"]
assert got == "Eswatini", f"bug present: got {got!r}, expected 'Eswatini'"