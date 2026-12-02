import json, os, re, uuid, requests
from urllib.parse import urlsplit

BASE = os.environ["BASE_URL"].rstrip("/")
H = json.loads(os.environ["AUTH_HEADERS"])
ORIGIN = f"{urlsplit(BASE).scheme}://{urlsplit(BASE).netloc}"
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")

s = requests.Session(); s.headers.update(H)

def get_json(path):
    r = s.get(BASE + path)
    if r.status_code in (401, 403): raise RuntimeError(f"GET {path} unauthorized: {r.status_code}, body={r.text[:200]!r}")
    if r.status_code != 200: raise RuntimeError(f"GET {path} status {r.status_code}, body={r.text[:200]!r}")
    try: return r.json()
    except ValueError: raise RuntimeError(f"GET {path} non-JSON body={r.text[:200]!r}")

users = get_json("/users").get("users")
if not users: raise RuntimeError("GET /users missing 'users' key or empty users list")
email = None
for u in users:
    uname = u.get("name")
    if not uname: continue
    detail = get_json(f"/users/{uname}")
    for v in detail.values():
        m = EMAIL_RE.search(v) if isinstance(v, str) else None
        if m: email = m.group(0); break
    if email: break
if not email: raise RuntimeError(f"no email found; sample user keys={list(users[0].keys())}")

username = f"bug-{uuid.uuid4().hex[:8]}"
data = {"name": username, "username": username, "email": email, "password": "Password123!",
        "passwordRepeat": "Password123!", "password_repeat": "Password123!", "confirmPassword": "Password123!"}
resp = s.post(BASE + "/users", headers={"Origin": ORIGIN, "Referer": BASE + "/users", "X-Requested-With": "XMLHttpRequest"}, data=data)
if resp.status_code in (401, 403, 404, 405):
    raise RuntimeError(f"POST /users failed unexpectedly: {resp.status_code}, body={resp.text[:200]!r}")
assert resp.status_code == 409, f"bug present: got {resp.status_code}, expected 409; body={resp.text[:200]!r}"