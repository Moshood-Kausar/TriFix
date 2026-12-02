import os
import requests

base = os.environ.get("MASTER_URL") or os.environ.get("BASE_URL")
if not base:
    raise RuntimeError("missing MASTER_URL/BASE_URL")
url = base.rstrip("/") + "/3,013c6a774d"

try:
    resp = requests.get(url, allow_redirects=False, timeout=5)
except requests.RequestException as e:
    raise RuntimeError(f"request failed for {url}: {e}") from e

if resp.status_code == 404:
    try:
        body = resp.json()
    except Exception:
        body = resp.text
    raise AssertionError(f"bug present: master returned 404 for readonly-volume file request; body={body!r}")

assert resp.status_code in (200, 301, 302, 303, 307, 308), \
    f"bug present: got status {resp.status_code}, headers={dict(resp.headers)}"
if resp.status_code in (301, 302, 303, 307, 308):
    loc = resp.headers.get("Location")
    assert loc, f"bug present: redirect without Location header; headers={dict(resp.headers)}"