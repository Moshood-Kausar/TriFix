import json, os, requests

base = os.environ["BASE_URL"].rstrip("/")
headers = json.loads(os.environ["AUTH_HEADERS"])
headers.setdefault("Accept", "application/json")

root = requests.get(base + "/", headers=headers, timeout=10)
if root.status_code in (401, 403):
    raise RuntimeError(f"auth failure on /: status={root.status_code}, content-type={root.headers.get('Content-Type')!r}")
if root.status_code == 404:
    raise RuntimeError(f"missing root endpoint: status=404, content-type={root.headers.get('Content-Type')!r}")

try:
    resp = requests.get(base + "/schemas/track", headers=headers, timeout=10)
except requests.TooManyRedirects as e:
    raise AssertionError("bug present: redirect loop when fetching /schemas/track") from e

if resp.status_code in (401, 403):
    raise RuntimeError(f"auth failure on /schemas/track: status={resp.status_code}, content-type={resp.headers.get('Content-Type')!r}")
if resp.status_code == 404:
    raise RuntimeError(f"missing endpoint /schemas/track: status=404, location={resp.headers.get('Location')!r}, content-type={resp.headers.get('Content-Type')!r}")
assert resp.status_code == 200, f"bug present: got HTTP {resp.status_code}, expected 200; location={resp.headers.get('Location')!r}"
schema = resp.json()
assert isinstance(schema, dict), f"bug present: got JSON {type(schema).__name__}, expected object"