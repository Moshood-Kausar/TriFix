import os, json, time, requests

BASE = os.environ["BASE_URL"].rstrip("/")
G = "/consumers/my_json_consumer1"
HEADERS = {"Content-Type": "application/vnd.kafka.v2+json"}
READ_HEADERS = {"Accept": "application/vnd.kafka.json.v2+json"}

def url(p): return BASE + p

def create(inst):
    r = requests.post(url(G), headers=HEADERS,
                      data=json.dumps({"name": inst, "format": "json", "auto.offset.reset": "earliest"}),
                      timeout=5)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"create {inst} failed: {r.status_code}, body={r.text[:200]!r}")

def subscribe(inst):
    r = requests.post(url(f"{G}/instances/{inst}/subscription"), headers=HEADERS,
                      data=json.dumps({"topics": ["test1"]}), timeout=5)
    if r.status_code not in (200, 204):
        raise RuntimeError(f"subscribe {inst} failed: {r.status_code}, body={r.text[:200]!r}")

def read(inst):
    start = time.monotonic()
    try:
        r = requests.get(url(f"{G}/instances/{inst}/records"), headers=READ_HEADERS, params={"timeout": 1}, timeout=5)
    except requests.RequestException as e:
        raise AssertionError(f"bug present: read from {inst} hung or timed out: {e}") from e
    dt = time.monotonic() - start
    assert r.status_code == 200 and dt < 5, f"bug present: read from {inst} got {r.status_code} in {dt:.2f}s, body={r.text[:200]!r}"

for inst in ("my_consumer_instance1", "my_consumer_instance2"):
    try: requests.delete(url(f"{G}/instances/{inst}"), timeout=2)
    except requests.RequestException: pass
    create(inst)
    subscribe(inst)

for inst in ("my_consumer_instance1", "my_consumer_instance1", "my_consumer_instance2", "my_consumer_instance1"):
    read(inst)