import os
import requests

base = os.environ.get("S3_URL") or os.environ["BASE_URL"]
bucket = "aa"
key = "a"

requests.put(f"{base}/{bucket}/{key}", data=b"ab", timeout=5)
requests.delete(f"{base}/{bucket}/{key}", timeout=5)  # best-effort cleanup
resp = requests.delete(f"{base}/{bucket}", timeout=5)

assert resp.status_code != 500, (
    f"bug present: deleting bucket {bucket!r} returned {resp.status_code}, "
    f"expected a non-500 response; body={resp.text[:200]!r}"
)