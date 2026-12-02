import os, json, requests
from urllib.parse import quote

base = os.environ["BASE_URL"]
headers = json.loads(os.environ["AUTH_HEADERS"])

r = requests.get(base + "/users", headers=headers, timeout=2)
try:
    data = r.json()
except Exception as e:
    raise RuntimeError(f"GET /users returned non-JSON: status={r.status_code}, body={r.text[:200]!r}") from e
if r.status_code != 200 or not isinstance(data, dict) or "users" not in data:
    raise RuntimeError(f"GET /users unexpected: status={r.status_code}, keys={list(data) if isinstance(data, dict) else type(data)}")
users = data["users"]
username = next((u.get("name") for u in users if isinstance(u, dict) and u.get("name")), None)
if not username:
    raise RuntimeError(f"no user name found in users={users!r}")

try:
    resp = requests.delete(base + "/users/" + quote(username, safe=""), headers=headers, timeout=2)
except requests.RequestException as e:
    raise AssertionError(f"bug present: DELETE /users/{username} did not return a response: {e}") from e

assert resp.status_code < 300, f"bug present: DELETE /users/{username} got status {resp.status_code}, expected 2xx"