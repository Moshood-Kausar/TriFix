import os
import requests

base = os.environ["BASE_URL"]
url = base + "/v2/alpha/VAT"
resp = requests.get(url, timeout=10)

if resp.status_code != 200:
    raise RuntimeError(f"GET {url} failed: status={resp.status_code}, body={resp.text[:200]!r}")

data = resp.json()
if "capital" not in data:
    raise RuntimeError(f"capital field missing; keys={sorted(data.keys())}")

got = data["capital"]
expected = "Vatican City"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"