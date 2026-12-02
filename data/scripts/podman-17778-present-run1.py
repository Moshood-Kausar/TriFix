import io
import os
import tarfile
import requests

base = os.environ["BASE_URL"].rstrip("/")
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tar:
    data = b"FROM scratch\nLABEL bug=1\n"
    info = tarfile.TarInfo("Dockerfile")
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))
body = buf.getvalue()

params = {"dockerfile": "Dockerfile", "t": "bugpull", "pull": "always"}
headers = {"Content-Type": "application/x-tar"}

resp = None
for path in ("/libpod/build", "/build"):
    r = requests.post(base + path, params=params, data=body, headers=headers, timeout=15)
    if r.status_code != 404:
        resp = r
        break
if resp is None:
    raise RuntimeError("build endpoint missing: /libpod/build=404, /build=404")

assert resp.ok and '"stream"' in resp.text, \
    f"bug present: status={resp.status_code}, body={resp.text[:120]!r}"