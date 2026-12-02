import os
import requests

base = os.environ["BASE_URL"]
resp = requests.get(base + "/v2/name/Vatican%20City", timeout=5)
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code}, body={resp.text[:200]!r}")
data = resp.json()
if not isinstance(data, list) or not data:
    raise RuntimeError(f"expected a non-empty JSON array, got {type(data).__name__}: {data!r}")
country = data[0]
if "capital" not in country:
    raise RuntimeError(f"missing capital field, keys={sorted(country.keys())}")
got = country["capital"]
expected = "Vatican City"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"