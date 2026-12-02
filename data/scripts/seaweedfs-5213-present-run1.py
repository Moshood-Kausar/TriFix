import os
import requests

base = os.environ.get("MASTER_URL", os.environ["BASE_URL"]).rstrip("/")
url = base + "/dir/assign"
params = {"collection": "nntp", "count": "10000", "replication": "001"}

try:
    r = requests.get(url, params=params, timeout=3)
except requests.Timeout as e:
    raise AssertionError(f"bug present: /dir/assign timed out after 3s for {params}") from e
except requests.RequestException as e:
    raise RuntimeError(f"/dir/assign request failed: {e}") from e

if r.status_code != 200:
    try:
        body = r.json()
        detail = list(body.keys()) if isinstance(body, dict) else body
    except Exception:
        detail = r.text[:200]
    raise RuntimeError(f"unexpected status {r.status_code}: {detail!r}")

assert r.status_code == 200, f"bug present: got status {r.status_code}, expected 200"