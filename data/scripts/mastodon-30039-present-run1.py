import os, uuid, requests
from datetime import datetime, timedelta, timezone

base = os.environ["BASE_URL"]
auth = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
headers = {**auth, "Idempotency-Key": uuid.uuid4().hex}
scheduled_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
body = {"status": "Test", "spoiler_text": "", "visibility": "private", "sensitive": False, "media_ids": [], "media_attributes": [], "scheduled_at": scheduled_at, "language": "en"}

def post(n):
    r = requests.post(base + "/api/v1/statuses", headers=headers, json=body, timeout=10)
    if not r.ok:
        raise RuntimeError(f"POST {n} failed: {r.status_code} {r.text[:200]}")
    try:
        j = r.json()
    except Exception as e:
        raise RuntimeError(f"POST {n} bad JSON: {e}; status={r.status_code} body={r.text[:200]}")
    if not isinstance(j, dict) or "id" not in j:
        raise RuntimeError(f"POST {n} missing id field; got type={type(j).__name__} keys={list(j)[:20] if isinstance(j, dict) else None}")
    return j["id"]

id1, id2 = post(1), post(2)
assert id1 == id2, f"bug present: got ids {id1!r} and {id2!r} for same Idempotency-Key"