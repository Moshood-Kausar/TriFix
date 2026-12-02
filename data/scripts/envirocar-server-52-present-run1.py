import json, os, uuid, requests

base = os.environ["BASE_URL"]
headers = json.loads(os.environ["AUTH_HEADERS"])

r = requests.get(base + "/users", headers=headers)
if r.status_code != 200:
    raise RuntimeError(f"GET /users -> {r.status_code}, body={r.text[:200]}")
j = r.json()
users = j.get("users") if isinstance(j, dict) else None
if not users or not isinstance(users[0], dict) or "name" not in users[0]:
    raise RuntimeError(f"unexpected /users payload: keys={list(j) if isinstance(j, dict) else type(j)}")
username = users[0]["name"]

r = requests.get(f"{base}/users/{username}", headers=headers)
if r.status_code != 200:
    raise RuntimeError(f"GET /users/{username} -> {r.status_code}, body={r.text[:200]}")
detail = r.json()
if not isinstance(detail, dict):
    raise RuntimeError(f"unexpected user detail type: {type(detail)}")
mail = detail.get("mail") or detail.get("email")
if not mail:
    raise RuntimeError(f"missing mail in user detail: keys={list(detail)}")

payload = {"name": f"{username}_{uuid.uuid4().hex[:8]}", "mail": mail, "password": "Test12345!"}
r = requests.post(base + "/users", headers=headers, json=payload)
assert r.status_code == 409, f"bug present: got {r.status_code}, expected 409; body={r.text[:200]}"