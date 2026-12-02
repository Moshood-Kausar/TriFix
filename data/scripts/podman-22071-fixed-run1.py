import io, os, tarfile, gzip, requests

base = os.environ["BASE_URL"].rstrip("/")
buf = io.BytesIO()
content = b"FROM scratch\nLABEL test=multiarch\n"
with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
    with tarfile.open(fileobj=gz, mode="w") as tar:
        for name in ("Containerfile", "Dockerfile"):
            ti = tarfile.TarInfo(name)
            ti.size = len(content)
            tar.addfile(ti, io.BytesIO(content))
url = base + "/v4.0.0/libpod/build"
r = requests.post(
    url,
    params={"platform": "linux/arm64,linux/amd64", "t": "quay.io/mytestcontainer"},
    headers={"Content-Type": "application/tar", "Content-Encoding": "gzip"},
    data=buf.getvalue(),
    timeout=30,
)
if r.status_code == 404:
    raise RuntimeError(f"build endpoint missing: HTTP 404, body={r.text[:200]!r}")
assert 200 <= r.status_code < 300, f"bug present: got status {r.status_code}, expected 2xx; body={r.text[:300]!r}"