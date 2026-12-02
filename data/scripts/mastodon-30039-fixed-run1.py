import os, uuid, requests
from datetime import datetime, timedelta, timezone

base = os.environ["BASE_URL"]
auth = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
key = "idem-" + uuid.uuid4().hex
marker = "bug-" + uuid.uuid4().hex
scheduled_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
payload = {"status": "Test " + marker, "spoiler_text": "", "visibility": "private", "sensitive": False, "media_ids": [], "media_attributes": [], "scheduled_at": scheduled_at, "language": "en"}
headers = {**auth, "Idempotency-Key": key}

def count_matches():
    r = requests.get(base + "/api/v1/scheduled_statuses", headers=auth, params={"limit": 100}, timeout=10)
    if r.status_code != 200:
        raise RuntimeError(f"GET scheduled_statuses failed: {r.status_code} {r.text[:200]}")
    data = r.json()
    if not isinstance(data, list):
        raise RuntimeError(f"expected list from scheduled_statuses, got {type(data).__name__}")
    def has(o):
        if isinstance(o, dict): return any(has(v) for v in o.values())
        if isinstance(o, list): return any(has(v) for v in o)
        return isinstance(o, str) and marker in o
    return sum(1 for item in data if has(item))

before = count_matches()
requests.post(base + "/api/v1/statuses", headers=headers, json=payload, timeout=10)
requests.post(base + "/api/v1/statuses", headers=headers, json=payload, timeout=10)
after = count_matches()
assert after == before + 1, f"bug present: expected one scheduled status for {marker!r}, before={before}, after={after}"