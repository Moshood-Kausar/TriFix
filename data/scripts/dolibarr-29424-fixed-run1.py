import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
url = base + "/members/999999/categories"
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

resp = requests.get(url, headers=headers, timeout=10)
try:
    data = resp.json()
except Exception:
    raise RuntimeError(f"expected JSON; got status {resp.status_code}, content-type {resp.headers.get('content-type')}, body {resp.text[:200]!r}")

if resp.status_code != 404:
    shape = list(data.keys()) if isinstance(data, dict) else type(data).__name__
    raise AssertionError(f"bug present: got status {resp.status_code}, expected 404; response shape {shape}")

if not isinstance(data, dict) or "error" not in data or "message" not in data["error"]:
    shape = list(data.keys()) if isinstance(data, dict) else type(data).__name__
    raise RuntimeError(f"expected error.message in response, got {shape}")

got = data["error"]["message"]
expected = "Not Found: Member not found"
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"