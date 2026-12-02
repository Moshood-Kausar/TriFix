import os
import requests

base = os.environ["BASE_URL"]
url = base + "/v2/alpha/tcd"
resp = requests.get(url, timeout=5)
if resp.status_code != 200:
    raise RuntimeError(f"GET {url} -> {resp.status_code}, content-type={resp.headers.get('content-type')!r}")
data = resp.json()
if "borders" not in data:
    raise RuntimeError(f"missing 'borders' field; keys={sorted(data.keys())}")
borders = data["borders"]
assert "SDN" in borders, f"bug present: got borders={borders!r}, expected 'SDN' to be present"