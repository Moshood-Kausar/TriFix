import os
import requests

url = os.environ["BASE_URL"] + "/members/999999/categories"
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
r = requests.get(url, headers=headers, timeout=10)

if r.status_code in (401, 403):
    raise RuntimeError(f"auth failed: HTTP {r.status_code}, body={r.text[:200]!r}")

assert r.status_code >= 400, (
    f"bug present: got HTTP {r.status_code} with body {r.text[:200]!r}, "
    f"expected an error for non-existing member"
)