import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
resp = requests.get(f"{base}/v2/name/Georgia", params={"fullText": "true"})
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code}, body={resp.text[:200]!r}")

data = resp.json()
if not isinstance(data, list) or not data:
    raise RuntimeError(f"expected JSON array with items, got {type(data).__name__}: {data!r}")

item = data[0]
if "timezones" not in item:
    raise RuntimeError(f"missing 'timezones' field; keys={sorted(item.keys())}")

got = item["timezones"]
expected = ["UTC+04:00"]
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"