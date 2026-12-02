import os
import uuid
import requests

base = os.environ["S3_URL"].rstrip("/")
bucket = "bug-" + uuid.uuid4().hex[:10]

r = requests.put(f"{base}/{bucket}")
if r.status_code not in (200, 201, 204, 409):
    raise RuntimeError(f"bucket create failed: status={r.status_code}, body={r.text[:200]!r}")

r = requests.get(f"{base}/{bucket}?versioning")
if r.status_code != 200:
    raise RuntimeError(f"get-bucket-versioning failed: status={r.status_code}, body={r.text[:200]!r}")

body = r.text
assert "VersioningConfiguration" in body and "<Status>Suspended</Status>" in body, (
    f"bug present: got body={body!r}"
)