import os
import requests

base = os.environ["BASE_URL"]
resp = requests.get(base + "/v2/alpha/KWT")
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code}, content-type={resp.headers.get('content-type')!r}")
data = resp.json()
if "borders" not in data:
    raise RuntimeError(f"missing 'borders' field; keys present: {sorted(data.keys())}")
got = data["borders"]
expected = ["IRQ", "SAU"]
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"