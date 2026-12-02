import os, requests

url = os.environ["BASE_URL"] + "/api/v2/suggestions"
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
resp = requests.get(url, headers=headers)
if resp.status_code != 200:
    raise RuntimeError(f"GET /api/v2/suggestions failed: status={resp.status_code}, body={resp.text[:200]!r}")
data = resp.json()
if not isinstance(data, list) or not data:
    raise RuntimeError(f"unexpected payload: type={type(data).__name__}, len={len(data) if isinstance(data, list) else 'n/a'}")
first = data[0]
if "source" not in first:
    raise RuntimeError(f"missing 'source' field; keys={sorted(first.keys())}")
source = first["source"]
assert isinstance(source, str), f"bug present: got {type(source).__name__} {source!r}, expected string"