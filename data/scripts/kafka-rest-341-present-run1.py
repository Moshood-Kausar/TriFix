import os, time, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
ctype = "application/vnd.kafka.v2+json"
accept = "application/vnd.kafka.json.v2+json"
s = uuid.uuid4().hex[:8]
group = f"my_json_consumer1_{s}"
n1, n2 = f"my_consumer_instance1_{s}", f"my_consumer_instance2_{s}"

def create(name):
    r = requests.post(base + f"/consumers/{group}", headers={"Content-Type": ctype},
                      json={"name": name, "format": "json", "auto.offset.reset": "earliest"}, timeout=5)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"create failed: {r.status_code}, body={r.text[:200]!r}")
    try:
        data = r.json()
    except Exception:
        raise RuntimeError(f"create response not JSON: {r.status_code}, body={r.text[:200]!r}")
    if not isinstance(data, dict):
        raise RuntimeError(f"create response not object: {data!r}")
    return data.get("instance_id") or data.get("name") or data.get("base_uri", "").rstrip("/").rsplit("/", 1)[-1] or name

def subscribe(inst):
    r = requests.post(base + f"/consumers/{group}/instances/{inst}/subscription",
                      headers={"Content-Type": ctype}, json={"topics": ["test1"]}, timeout=5)
    if r.status_code not in (200, 204):
        raise RuntimeError(f"subscribe failed: {r.status_code}, body={r.text[:200]!r}")

def read(inst):
    t = time.monotonic()
    try:
        r = requests.get(base + f"/consumers/{group}/instances/{inst}/records",
                         headers={"Accept": accept}, timeout=5)
    except requests.Timeout as e:
        raise AssertionError(f"bug present: records call timed out for {inst}") from e
    dt = time.monotonic() - t
    assert r.status_code in (200, 204), f"bug present: status {r.status_code} for {inst}, body={r.text[:200]!r}"
    assert dt < 2, f"bug present: records call for {inst} took {dt:.2f}s"

i1, i2 = create(n1), create(n2)
subscribe(i1); subscribe(i2)
read(i1); read(i1); read(i2); read(i1)