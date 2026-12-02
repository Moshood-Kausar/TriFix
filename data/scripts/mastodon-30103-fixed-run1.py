import os, uuid, requests

BASE = os.environ["BASE_URL"]
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def j(r):
    try:
        return r.json()
    except Exception:
        return {"_text": r.text[:200]}

def payload(ep):
    return {
        "subscription[endpoint]": ep,
        "subscription[keys][p256dh]": "p256dh-" + ep[-8:],
        "subscription[keys][auth]": "auth-" + ep[-8:],
        "data[alerts][follow]": "true",
        "data[alerts][favourite]": "true",
        "data[alerts][reblog]": "true",
        "data[alerts][mention]": "true",
        "data[alerts][poll]": "true",
    }

eps = [f"https://example.com/push/{uuid.uuid4().hex}" for _ in range(5)]
for ep in eps:
    r = requests.post(BASE + "/api/v1/push/subscription", headers=H, data=payload(ep))
    if r.status_code >= 400:
        raise RuntimeError(f"POST push/subscription failed: {r.status_code}, keys={list(j(r))}")

r = requests.get(BASE + "/api/v1/push/subscription", headers=H)
cur = j(r)
if r.status_code != 200 or not isinstance(cur, dict):
    raise RuntimeError(f"expected current subscription after POSTs, got {r.status_code}, keys={list(cur) if isinstance(cur, dict) else type(cur).__name__}")
assert cur.get("endpoint") == eps[-1], f"bug present: got endpoint {cur.get('endpoint')!r}, expected {eps[-1]!r}"

r = requests.delete(BASE + "/api/v1/push/subscription", headers=H)
if r.status_code >= 400 and r.status_code != 404:
    raise RuntimeError(f"DELETE push/subscription failed: {r.status_code}, keys={list(j(r))}")

r = requests.get(BASE + "/api/v1/push/subscription", headers=H)
assert r.status_code == 404, f"bug present: expected subscription removed after DELETE, got {r.status_code}, body={j(r)}"