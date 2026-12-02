import os, json, requests
from urllib.parse import quote

BASE = os.environ["BASE_URL"]
H = json.loads(os.environ["AUTH_HEADERS"])

r = requests.get(f"{BASE}/users", headers=H, timeout=5)
if r.status_code != 200:
    raise RuntimeError(f"GET /users returned {r.status_code}, body={r.text[:200]!r}")
try:
    data = r.json()
except ValueError as e:
    raise RuntimeError(f"GET /users non-JSON body={r.text[:200]!r}") from e
if "users" not in data:
    raise RuntimeError(f"GET /users JSON keys={list(data.keys())}")
users = data["users"]
if not users:
    raise RuntimeError(f"GET /users returned empty users list: {data!r}")
user = users[0]
if "name" not in user:
    raise RuntimeError(f"user object keys={list(user.keys())}")
name = user["name"]

path = quote(name, safe="")
try:
    d = requests.delete(f"{BASE}/users/{path}", headers=H, timeout=5)
except requests.RequestException as e:
    raise AssertionError(f"bug present: DELETE /users/{name} failed with {e.__class__.__name__}: {e}") from e
assert d.status_code < 400, f"bug present: DELETE /users/{name} returned {d.status_code}, body={d.text[:200]!r}"

g = requests.get(f"{BASE}/users/{path}", headers=H, timeout=5)
assert g.status_code == 404, f"bug present: user still exists after delete, GET returned {g.status_code}, body={g.text[:200]!r}"