import os
import requests

base = os.environ["BASE_URL"]
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
r = requests.get(base + "/api/v2/suggestions", headers=headers, timeout=10)
if r.status_code != 200:
    raise RuntimeError(f"GET /api/v2/suggestions failed: status={r.status_code}, body={r.text[:200]!r}")
try:
    data = r.json()
except Exception as e:
    raise RuntimeError(f"invalid JSON from /api/v2/suggestions: {e}")
if not isinstance(data, list) or not data:
    raise RuntimeError(f"expected non-empty JSON array, got {type(data).__name__}: {data!r}")
for i, item in enumerate(data):
    if not isinstance(item, dict):
        raise RuntimeError(f"expected suggestion object at index {i}, got {type(item).__name__}: {item!r}")
    if "source" not in item:
        raise RuntimeError(f"missing 'source' in suggestion {i}; keys={sorted(item.keys())}")
    source = item["source"]
    assert isinstance(source, str), f"bug present at index {i}: got {source!r} ({type(source).__name__}), expected source to be a string"