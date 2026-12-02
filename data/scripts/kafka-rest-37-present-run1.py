import os, uuid, requests
from urllib.parse import quote

B = os.environ["BASE_URL"].rstrip("/")

def J(r):
    try:
        return r.json()
    except ValueError:
        return None

def topics_from(v):
    if isinstance(v, dict):
        v = v.get("topics", v)
    out = []
    if isinstance(v, list):
        for x in v:
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                for k in ("name", "topic_name", "topic"):
                    if x.get(k):
                        out.append(x[k]); break
    return [t for t in dict.fromkeys(out) if t]

r = requests.get(B + "/topics", timeout=5)
data = J(r)
topics = [t for t in topics_from(data) if not t.startswith("_")] or topics_from(data)
if r.status_code != 200 or len(topics) < 2:
    raise RuntimeError(f"/topics failed: status={r.status_code}, keys={list(data.keys()) if isinstance(data, dict) else type(data).__name__}, topics={topics!r}")

g, i = "g_" + uuid.uuid4().hex[:8], "i_" + uuid.uuid4().hex[:8]
payload = {"name": i, "format": "binary", "auto.offset.reset": "smallest"}
for ct in ("application/vnd.kafka.binary.v1+json", "application/vnd.kafka.v1+json", "application/vnd.kafka.binary.v2+json", "application/vnd.kafka.v2+json", "application/json"):
    cr = requests.post(f"{B}/consumers/{quote(g, safe='')}", headers={"Content-Type": ct, "Accept": ct}, json=payload, timeout=5)
    cj = J(cr) or {}
    if cr.status_code in (200, 201, 204):
        i = cj.get("instance_id") or cj.get("name") or (cj.get("base_uri", "").rstrip("/").rsplit("/", 1)[-1]) or i
        break
else:
    raise RuntimeError(f"create consumer failed: {[(ct, requests.post(f'{B}/consumers/{quote(g, safe=\"\")}', headers={'Content-Type': ct, 'Accept': ct}, json=payload, timeout=5).status_code) for ct in ()]!r}")

u = f"{B}/consumers/{quote(g, safe='')}/instances/{quote(i, safe='')}/topics/{{}}"
h = {"Accept": "application/vnd.kafka.binary.v1+json"}
r1 = requests.get(u.format(quote(topics[0], safe='')), headers=h, params={"max_bytes": 1}, timeout=10)
if r1.status_code not in (200, 204):
    raise RuntimeError(f"first read failed: status={r1.status_code}, body={r1.text[:200]!r}")
r2 = requests.get(u.format(quote(topics[1], safe='')), headers=h, params={"max_bytes": 1}, timeout=10)
assert r2.status_code != 500, f"bug present: got {r2.status_code}, expected non-500; body={r2.text[:200]!r}"