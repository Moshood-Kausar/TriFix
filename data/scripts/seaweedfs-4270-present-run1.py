import os
import requests

base = os.environ.get("FILER_URL")
if not base:
    raise RuntimeError("FILER_URL env var missing")
url = base.rstrip("/") + "/foo/"

r1 = requests.post(url, timeout=5)
if r1.status_code not in (201, 409, 500):
    raise RuntimeError(f"unexpected initial POST status {r1.status_code}, body={r1.text[:200]!r}")

r2 = requests.post(url, timeout=5)
got = r2.status_code
assert got == 409, f"bug present: got {got!r}, expected 409; body={r2.text[:200]!r}"