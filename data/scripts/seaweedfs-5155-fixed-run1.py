import os
import requests
import xml.etree.ElementTree as ET

base = (os.getenv("S3_URL") or os.environ["BASE_URL"]).rstrip("/")
bucket = "mybucket"

put = requests.put(f"{base}/{bucket}")
if put.status_code not in (200, 201, 204, 409):
    raise RuntimeError(f"bucket create failed: status={put.status_code}, body={put.text[:200]!r}")

resp = requests.get(f"{base}/{bucket}?versioning")
if resp.status_code != 200:
    try:
        extra = f"json keys={list(resp.json().keys())}"
    except Exception:
        extra = f"body={resp.text[:200]!r}"
    raise RuntimeError(f"get-bucket-versioning failed: status={resp.status_code}, {extra}")

root = ET.fromstring(resp.content)
tag = root.tag.rsplit("}", 1)[-1]
assert tag == "VersioningConfiguration", (
    f"bug present: got root {tag!r}, expected 'VersioningConfiguration'; body={resp.text!r}"
)
status = next((el.text for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "Status"), None)
assert status == "Suspended", f"bug present: got status {status!r}, expected 'Suspended'; body={resp.text!r}"