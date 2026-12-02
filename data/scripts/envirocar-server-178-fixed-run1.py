import json
import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
headers = json.loads(os.environ["AUTH_HEADERS"])
statuses = []

for path in ("/schema/track.json", "/schemas/track.json"):
    url = base + path
    try:
        resp = requests.get(url, headers=headers, timeout=10)
    except requests.TooManyRedirects as e:
        raise AssertionError(f"bug present: redirect loop while fetching {url}: {e}")
    statuses.append((url, resp.status_code, resp.headers.get("Location"), resp.headers.get("Content-Type")))
    if resp.status_code in (401, 403, 404):
        continue
    assert resp.status_code == 200, (
        f"bug present: got HTTP {resp.status_code} from {resp.url!r}; "
        f"Location={resp.headers.get('Location')!r}; Content-Type={resp.headers.get('Content-Type')!r}"
    )
    break
else:
    raise RuntimeError(
        "could not reach schema resource; "
        + "; ".join(f"{u} -> HTTP {s}, Location={l!r}, Content-Type={ct!r}" for u, s, l, ct in statuses)
    )