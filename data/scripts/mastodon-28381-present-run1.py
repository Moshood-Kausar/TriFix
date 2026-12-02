import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
url = base + "/api/v1/directory"
r = requests.get(
    url,
    headers=headers,
    params={"order": "active", "local": "false", "limit": 20},
    timeout=10,
)
assert r.status_code == 200, (
    f"bug present: GET /api/v1/directory?order=active&local=false&limit=20 "
    f"returned {r.status_code}, body={r.text[:200]!r}"
)
ct = r.headers.get("content-type", "")
assert "json" in ct.lower(), (
    f"bug present: expected JSON response, got content-type {ct!r}, "
    f"status={r.status_code}, body={r.text[:200]!r}"
)
data = r.json()
assert isinstance(data, list), (
    f"bug present: expected a list of profiles, got {type(data).__name__}"
)