import gzip
import io
import os
import tarfile

import requests

base = os.environ["BASE_URL"].rstrip("/")
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tf:
    data = b"FROM scratch\nLABEL bugtest=1\n"
    ti = tarfile.TarInfo("Containerfile")
    ti.size = len(data)
    tf.addfile(ti, io.BytesIO(data))

url = base + "/v4.0.0/libpod/build"
r = requests.post(
    url,
    params={"platform": "linux/arm64,linux/amd64", "t": "quay.io/mytestcontainer"},
    headers={"Content-Type": "application/tar", "Content-Encoding": "gzip"},
    data=gzip.compress(buf.getvalue()),
    timeout=30,
)

if r.status_code == 404:
    raise RuntimeError(f"build endpoint missing at {url}: status={r.status_code}, body={r.text[:200]!r}")
assert r.ok, f"bug present: got status {r.status_code}, body={r.text[:300]!r}"