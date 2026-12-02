import os
import requests

base = os.environ.get("WEBDAV_URL") or os.environ["BASE_URL"]
path = "/buckets/warp-benchmark-bucket/xyla1SAS/99.dIWkjopAvnLG(3VR.rnd"
resp = requests.head(base + path, timeout=5, allow_redirects=False)
assert resp.status_code == 200, f"bug present: got HTTP {resp.status_code}, expected 200 for existing file at {path}"