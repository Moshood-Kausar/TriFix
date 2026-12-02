import os
import requests

base = os.environ["S3_URL"].rstrip("/")
resp = requests.put(f"{base}/aa/a", data=b"ab", timeout=5)
assert resp.status_code == 400, (
    f"bug present: got {resp.status_code}, expected 400 for invalid bucket name; "
    f"body={resp.text[:200]!r}"
)