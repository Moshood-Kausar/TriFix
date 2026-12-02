import os, requests

BASE = os.environ["BASE_URL"].rstrip("/")
HDRS = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
TARGET = "Member type deleted"
paths = ["/members/types/89327434", "/memberstypes/89327434"]

def find(v, p=""):
    if isinstance(v, dict):
        for k, val in v.items():
            r = find(val, f"{p}/{k}")
            if r is not None:
                return r
    elif isinstance(v, list):
        for i, val in enumerate(v):
            r = find(val, f"{p}[{i}]")
            if r is not None:
                return r
    elif v == TARGET:
        return p or "$"
    return None

missing = []
for path in paths:
    r = requests.get(BASE + path, headers=HDRS)
    try:
        data = r.json()
    except Exception:
        missing.append(f"{path}: status={r.status_code}, ctype={r.headers.get('content-type')}, body={r.text[:120]!r}")
        continue
    loc = find(data)
    assert loc is None, f"bug present: found {TARGET!r} at {loc} in response from {path}: {data!r}"
    break
else:
    raise RuntimeError("No usable JSON response from candidate endpoints: " + " | ".join(missing))