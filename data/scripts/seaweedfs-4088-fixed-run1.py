import os
import requests

base = os.environ.get("MASTER_URL", os.environ["BASE_URL"]).rstrip("/")
url = f"{base}/3,013c6a774d"
resp = requests.get(url, allow_redirects=False, timeout=5)
assert resp.status_code != 404, f"bug present: got {resp.status_code} for {url}, expected the file to be reachable via master"