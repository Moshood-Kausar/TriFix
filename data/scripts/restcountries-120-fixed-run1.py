import os
import requests

url = os.environ["BASE_URL"].rstrip("/") + "/v2/alpha/tcd"
resp = requests.get(url)
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code}, body={resp.text[:200]!r}")
data = resp.json()
if not isinstance(data, dict) or "borders" not in data:
    raise RuntimeError(f"missing borders field; keys={list(data.keys()) if isinstance(data, dict) else type(data)}")
borders = data["borders"]
assert "SDN" in borders, f"bug present: got borders={borders!r}, expected Sudan (SDN) to be included"