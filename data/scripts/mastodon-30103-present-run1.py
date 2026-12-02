import os, requests

base = os.environ["BASE_URL"].rstrip("/")
h = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def create(ep):
    payload = {
        "subscription[endpoint]": ep,
        "subscription[keys][p256dh]": "B" * 43,
        "subscription[keys][auth]": "A" * 22,
        "data[alerts][follow]": "true",
        "data[alerts][favourite]": "true",
        "data[alerts][reblog]": "true",
        "data[alerts][mention]": "true",
        "data[alerts][poll]": "true",
    }
    r = requests.post(base + "/api/v1/push/subscription", headers=h, data=payload, timeout=10)
    if r.status_code == 404:
        raise RuntimeError(f"push subscription endpoint missing: POST -> {r.status_code}, body={r.text[:200]!r}")
    if r.status_code >= 400:
        raise RuntimeError(f"create failed: status={r.status_code}, body={r.text[:200]!r}")
    return r

def find(obj, needle):
    if obj == needle: return True
    if isinstance(obj, dict): return any(find(v, needle) for v in obj.values())
    if isinstance(obj, list): return any(find(v, needle) for v in obj)
    return False

eps = [f"https://example.com/push/{i}" for i in range(5)]
for ep in eps:
    create(ep)
r = requests.get(base + "/api/v1/push/subscription", headers=h, timeout=10)
if r.status_code == 404:
    raise RuntimeError(f"current subscription missing after creates: GET -> {r.status_code}, body={r.text[:200]!r}")
if r.status_code >= 400:
    raise RuntimeError(f"get failed: status={r.status_code}, body={r.text[:200]!r}")
try:
    cur = r.json()
except Exception as e:
    raise RuntimeError(f"non-JSON subscription response: status={r.status_code}, body={r.text[:200]!r}") from e
assert find(cur, eps[-1]), f"bug present: latest subscription {eps[-1]!r} not reflected in {cur!r}"
assert not find(cur, eps[0]), f"bug present: old subscription {eps[0]!r} still visible in {cur!r}"