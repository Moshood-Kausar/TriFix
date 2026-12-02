import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
url = f"{base}/members/types/89327434"

resp = requests.get(url, headers=headers, timeout=10)
if resp.status_code in (401, 403):
    raise RuntimeError(f"auth failed: status={resp.status_code}, body={resp.text[:200]!r}")

try:
    payload = resp.json()
except Exception:
    raise RuntimeError(
        f"expected JSON from GET {url}, got status={resp.status_code}, "
        f"content-type={resp.headers.get('content-type')}, body={resp.text[:200]!r}"
    )

def find(obj, path="$"):
    if obj == "Member type deleted":
        return path
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = find(v, f"{path}.{k}")
            if p:
                return p
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            p = find(v, f"{path}[{i}]")
            if p:
                return p
    return None

loc = find(payload)
assert loc is None, f"bug present: GET returned deletion message at {loc}, payload={payload!r}"