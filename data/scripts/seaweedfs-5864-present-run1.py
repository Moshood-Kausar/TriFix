import os
import requests

base = os.environ.get("WEBDAV_URL")
if not base:
    raise RuntimeError("WEBDAV_URL is missing")

path = "/buckets/warp-benchmark-bucket/xyla1SAS/99.dIWkjopAvnLG(3VR.rnd"
resp = requests.head(base.rstrip("/") + path, timeout=5)

assert resp.status_code == 200, f"bug present: got HTTP {resp.status_code}, expected 200 for existing file"