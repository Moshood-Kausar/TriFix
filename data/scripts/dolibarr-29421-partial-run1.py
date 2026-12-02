import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
paths = ["/memberstypes/89327434", "/members/types/89327434"]

resp = None
for path in paths:
    resp = requests.get(base + path, headers=headers, timeout=10)
    if "API not found" not in resp.text:
        break
else:
    raise RuntimeError(
        f"endpoint missing; last status={resp.status_code}, "
        f"content-type={resp.headers.get('content-type')}, body={resp.text[:200]!r}"
    )

try:
    data = resp.json()
except Exception:
    raise RuntimeError(
        f"non-JSON response; status={resp.status_code}, "
        f"content-type={resp.headers.get('content-type')}, body={resp.text[:200]!r}"
    )

def find(obj, target, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = find(v, target, f"{path}.{k}")
            if p:
                return p
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            p = find(v, target, f"{path}[{i}]")
            if p:
                return p
    elif obj == target:
        return path

loc = find(data, "Member type deleted")
assert loc is None, f"bug present: found 'Member type deleted' at {loc}, response={data!r}"