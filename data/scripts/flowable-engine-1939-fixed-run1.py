import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
user = os.environ.get("AUTH_USER")
pw = os.environ.get("AUTH_PASSWORD")
if not user or not pw:
    raise RuntimeError("missing AUTH_USER/AUTH_PASSWORD")

url = base + "/query/tasks"
payload = {
    "includeTaskLocalVariables": True,
    "includeProcessVariables": True,
    "taskVariables": [{"name": "var_2", "value": "%Cd", "operation": "likeIgnoreCase"}],
}
r = requests.post(url, json=payload, auth=(user, pw), timeout=10)

if r.status_code == 404:
    raise RuntimeError(f"missing endpoint: POST {url} -> 404, body={r.text[:200]!r}")
if r.status_code in (401, 403):
    raise RuntimeError(f"auth failed: POST {url} -> {r.status_code}, body={r.text[:200]!r}")

assert r.status_code == 200, f"bug present: got HTTP {r.status_code}, body={r.text[:200]!r}"