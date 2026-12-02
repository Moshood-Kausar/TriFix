import os, json, requests
from urllib.parse import quote

B = os.environ["BASE_URL"].rstrip("/")
H = json.loads(os.environ["AUTH_HEADERS"])

def j(r):
    try:
        return r.json()
    except Exception:
        raise RuntimeError(f"expected JSON, got {r.status_code} {r.text[:200]!r}")

def usernames(x):
    if isinstance(x, list):
        out = []
        for i in x: out += usernames(i)
        return out
    if isinstance(x, dict):
        out = []
        for k, v in x.items():
            if k.lower() == "username" and isinstance(v, str): out.append(v)
            elif isinstance(v, (list, dict)): out += usernames(v)
        return out
    return []

def empty_friends(r):
    if r.status_code == 204: return True
    if r.status_code != 200: return False
    if not r.text.strip(): return True
    try: data = r.json()
    except Exception: return False
    return data in (None, [], {}) or not usernames(data)

r = requests.get(B + "/users", headers=H)
if r.status_code != 200: raise RuntimeError(f"GET /users -> {r.status_code} {r.text[:200]!r}")
data = j(r)
users = list(dict.fromkeys(usernames(data)))
if not users: raise RuntimeError(f"no usernames found in /users response type={type(data).__name__}")

target = None
for u in users:
    fr = requests.get(f"{B}/users/{quote(u, safe='')}/friends", headers=H)
    if empty_friends(fr):
        target = u
        break
if target is None: raise RuntimeError("no user with empty friends found")

r = requests.get(f"{B}/users/{quote(target, safe='')}/friend-activities", headers=H)
assert r.status_code == 200, f"bug present: GET friend-activities for {target!r} got HTTP {r.status_code}, body={r.text[:200]!r}"