import os
import requests

base = os.environ["BASE_URL"].rstrip("/")
headers = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

url = base + "/api/v1/directory?order=active&local=false&limit=20"
resp = requests.get(url, headers=headers)

assert resp.status_code == 200, f"bug present: got status {resp.status_code}, expected 200; body={resp.text[:200]!r}"
data = resp.json()
assert isinstance(data, list), f"bug present: got {type(data).__name__}, expected JSON array; body={resp.text[:200]!r}"