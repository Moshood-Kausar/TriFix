import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
url = base + "/query/tasks"
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
payload = {
    "includeTaskLocalVariables": True,
    "includeProcessVariables": True,
    "taskVariables": [{"name": "var_2", "value": "%Cd", "operation": "likeIgnoreCase"}],
}

resp = requests.post(url, json=payload, auth=auth)
if resp.status_code in (404, 405):
    raise RuntimeError(f"endpoint missing: HTTP {resp.status_code}, body={resp.text[:200]!r}")
if resp.status_code in (401, 403):
    raise RuntimeError(f"auth failed: HTTP {resp.status_code}, body={resp.text[:200]!r}")

assert resp.status_code == 200, f"bug present: got HTTP {resp.status_code}, body={resp.text[:200]!r}"