import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
url = base + "/v2/alpha/SZ"

resp = requests.get(url, timeout=10)
if resp.status_code != 200:
    raise RuntimeError(f"GET {url} returned status {resp.status_code}, body={resp.text[:200]!r}")

try:
    data = resp.json()
except Exception as e:
    raise RuntimeError(f"GET {url} did not return JSON: {e}; body={resp.text[:200]!r}")

if "name" not in data:
    raise RuntimeError(f"GET {url} JSON missing 'name'; keys={list(data.keys())}")

got = data["name"]
expected = "Eswatini"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"