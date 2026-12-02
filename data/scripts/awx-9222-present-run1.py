import os
import requests

base = os.environ["BASE_URL"]
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
url = base + "/api/v2/jobs/"
r = requests.get(url, params={"id__iexact": "1"}, auth=auth, timeout=10)

if r.status_code in (401, 403, 404):
    try:
        body = r.json()
        info = f"json keys={list(body)[:10]}" if isinstance(body, dict) else f"json={body!r}"
    except Exception:
        info = f"text={r.text[:200]!r}"
    raise RuntimeError(f"unexpected status {r.status_code} for {r.url}; {info}")

assert 400 <= r.status_code < 500, f"bug present: got HTTP {r.status_code}, expected a 4xx client error"