import io, os, tarfile, requests

base = os.environ["BASE_URL"].rstrip("/")
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tf:
    data = b"FROM scratch\nLABEL test=bug\n"
    ti = tarfile.TarInfo("Dockerfile")
    ti.size = len(data)
    tf.addfile(ti, io.BytesIO(data))
body = buf.getvalue()

resp = None
statuses = []
for path in ("/build", "/libpod/build"):
    r = requests.post(
        base + path,
        params={"dockerfile": "Dockerfile", "t": "bug-pull", "pull": "always"},
        headers={"Content-Type": "application/x-tar"},
        data=body,
        stream=True,
        timeout=10,
    )
    statuses.append(f"{path}={r.status_code}")
    if r.status_code != 404:
        resp = r
        break
if resp is None:
    raise RuntimeError("build endpoint missing: " + ", ".join(statuses))

first = next(resp.iter_lines(decode_unicode=True), None)
assert resp.status_code == 200 and first is not None, (
    f"bug present: status={resp.status_code}, first_line={first!r}, headers={dict(resp.headers)}"
)