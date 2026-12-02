import os, requests

base = os.environ["BASE_URL"].rstrip("/")

def post(path, **kw):
    return requests.post(base + path, timeout=20, **kw)

img = "docker.io/library/busybox:latest"
pull_errs = []
for path, params in (("/libpod/images/pull", {"reference": img, "quiet": True}),
                     ("/images/create", {"fromImage": "busybox", "tag": "latest"})):
    r = post(path, params=params)
    if r.status_code in (404, 405, 501):
        pull_errs.append(f"{path} status={r.status_code}")
        continue
    if r.status_code not in (200, 201, 204):
        raise RuntimeError(f"image pull failed via {path}: status={r.status_code}, body={r.text[:200]!r}")
    break
else:
    raise RuntimeError("no image-pull endpoint worked: " + " | ".join(pull_errs))

body = {"image": img, "command": ["/bin/sh"], "r_limits": [{"type": "memlock", "hard": -1, "soft": -1}]}
create_errs = []
for path in ("/libpod/containers/create", "/containers/create"):
    r = post(path, json=body)
    if r.status_code in (404, 405, 501):
        create_errs.append(f"{path} status={r.status_code}")
        continue
    assert 200 <= r.status_code < 300, f"bug present: got {r.status_code}, expected 2xx; body={r.text[:200]!r}"
    break
else:
    raise RuntimeError("no container-create endpoint worked: " + " | ".join(create_errs))