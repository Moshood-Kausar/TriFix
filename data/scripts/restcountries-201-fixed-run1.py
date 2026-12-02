import os
import requests

base = os.environ["BASE_URL"]
resp = requests.get(base + "/v2/capital/Tbilisi", timeout=5)
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status {resp.status_code}, body={resp.text[:200]!r}")

data = resp.json()
if not isinstance(data, list) or not data:
    keys = list(data.keys()) if isinstance(data, dict) else None
    raise RuntimeError(f"expected non-empty JSON list, got {type(data).__name__}, keys={keys}")

country = next((x for x in data if isinstance(x, dict) and x.get("capital") == "Tbilisi"), data[0])
if not isinstance(country, dict):
    raise RuntimeError(f"expected dict item, got {type(country).__name__}")
if "timezones" not in country:
    raise RuntimeError(f"missing timezones; available keys={list(country.keys())}")

got = country["timezones"]
assert got == ["UTC+04:00"], f"bug present: got {got!r}, expected ['UTC+04:00']"