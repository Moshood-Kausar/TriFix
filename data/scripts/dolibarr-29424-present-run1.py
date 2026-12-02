import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}
url = f"{base}/members/999999/categories"

resp = requests.get(url, headers=headers, timeout=10)
assert resp.status_code >= 400, f"bug present: got HTTP {resp.status_code}, body={resp.text!r}"