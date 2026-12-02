import os
import uuid
import requests

base = os.environ.get("FILER_URL") or os.environ["BASE_URL"]
path = f"/bug_{uuid.uuid4().hex}/"
url = base.rstrip("/") + path

r1 = requests.post(url)
if r1.status_code not in (200, 201):
    raise RuntimeError(f"setup failed creating dir: status={r1.status_code}, body={r1.text[:200]!r}")

r2 = requests.post(url)
assert 400 <= r2.status_code < 500, f"bug present: got {r2.status_code}, expected 4xx; body={r2.text[:200]!r}"