import os
import re
import requests

base = os.environ["BASE_URL"].rstrip("/")
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])

r = requests.get(f"{base}/api/v2/config/", auth=auth, timeout=10)
if r.status_code != 200:
    raise RuntimeError(f"/api/v2/config/ returned {r.status_code}, content-type={r.headers.get('content-type')!r}")

try:
    data = r.json()
except ValueError as e:
    raise RuntimeError(f"expected JSON from /api/v2/config/, got {r.text[:200]!r}") from e

if "ansible_version" not in data:
    raise RuntimeError(f"missing ansible_version; keys={sorted(data.keys())}")

got = data["ansible_version"]
assert re.fullmatch(r"\d+\.\d+\.\d+", got), (
    f"bug present: got ansible_version={got!r}, expected a plain semantic version like '2.11.0'"
)