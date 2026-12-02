import os, re, requests

base = os.environ["BASE_URL"].rstrip("/")
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
resp = requests.get(base + "/api/v2/config/", auth=auth, timeout=10)

if resp.status_code in (401, 403):
    raise RuntimeError(f"auth failed: status={resp.status_code}")
if resp.status_code != 200:
    raise RuntimeError(f"unexpected status={resp.status_code}, body={resp.text[:200]!r}")

try:
    data = resp.json()
except ValueError as e:
    raise RuntimeError(f"response not JSON: status={resp.status_code}, body={resp.text[:200]!r}") from e

if not isinstance(data, dict):
    raise RuntimeError(f"expected JSON object, got {type(data).__name__}: {data!r}")
if "ansible_version" not in data:
    raise RuntimeError(f"ansible_version missing; keys={sorted(data.keys())}")

got = data["ansible_version"]
assert isinstance(got, str) and re.fullmatch(r"\d+\.\d+\.\d+(?:[a-zA-Z0-9.+-]*)?", got), \
    f"bug present: got ansible_version={got!r}, expected parseable X.Y.Z-style version"