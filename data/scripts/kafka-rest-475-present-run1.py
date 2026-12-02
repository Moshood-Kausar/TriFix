import os, requests

BASE = os.environ["BASE_URL"].rstrip("/")
s = requests.Session()

def get(path):
    r = s.get(BASE + path, timeout=5)
    if r.status_code != 200:
        raise RuntimeError(f"{path} -> {r.status_code}: {r.text[:200]}")
    try:
        return r.json()
    except Exception as e:
        raise RuntimeError(f"{path} non-JSON: {r.text[:200]}") from e

def offs(x):
    o = []
    if isinstance(x, dict):
        if "offset" in x:
            try: o.append(int(x["offset"]))
            except: pass
        for v in x.values(): o.extend(offs(v))
    elif isinstance(x, list):
        for v in x: o.extend(offs(v))
    return o

raw = get("/topics")
raw = raw.get("topics", []) if isinstance(raw, dict) else raw
raw = raw if isinstance(raw, list) else []
topics = [(x if isinstance(x, str) else x.get("name") or x.get("topic_name")) for x in raw if isinstance(x, (str, dict))]
topics = [t for t in topics if t]
if not topics: raise RuntimeError("no topics found")
tested = False
for t in topics:
    try: sample = offs(get(f"/topics/{t}/partitions/0/messages?offset=0&count=11"))
    except RuntimeError: continue
    if 10 not in sample: continue
    tested = True
    got = offs(get(f"/topics/{t}/partitions/0/messages?offset=10&count=1"))
    if not got: raise RuntimeError(f"{t}: no offset field in response")
    assert got[0] == 10, f"bug present on topic {t}: got offset {got[0]!r}, expected 10; offsets={got!r}"
if not tested: raise RuntimeError(f"no topic/partition 0 with >=11 messages found; topics={topics!r}")