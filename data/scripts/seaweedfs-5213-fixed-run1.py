import os
import requests

base = os.environ.get("MASTER_URL") or os.environ["BASE_URL"]
params = {"collection": "nntp", "count": 10000, "replication": "001"}

try:
    r = requests.get(base + "/dir/assign", params=params, timeout=3)
except requests.Timeout as e:
    raise AssertionError(f"bug present: /dir/assign timed out for {params}") from e
except requests.RequestException as e:
    raise RuntimeError(f"request failed unexpectedly: {e}") from e

assert r.status_code == 406, f"bug present: got HTTP {r.status_code}, body={r.text[:200]!r}"
try:
    data = r.json()
except ValueError as e:
    raise RuntimeError(f"expected JSON body, got content-type={r.headers.get('content-type')!r}, body={r.text[:200]!r}") from e

if "error" not in data:
    raise RuntimeError(f"expected 'error' field, got keys={list(data) if isinstance(data, dict) else type(data)}")
assert "No more writable volumes" in data["error"], f"bug present: got error {data['error']!r}"