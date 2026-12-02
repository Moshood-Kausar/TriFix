import os, requests

B = os.environ["BASE_URL"].rstrip("/")

def get(path, params=None):
    r = requests.get(B + path, params=params, timeout=5)
    if r.status_code != 200:
        raise RuntimeError(f"{path} -> {r.status_code}: {r.text[:200]}")
    return r.json()

def first_offset(x):
    if isinstance(x, list):
        for i in x:
            try: return first_offset(i)
            except LookupError: pass
    elif isinstance(x, dict):
        if "offset" in x: return x["offset"]
        for k in ("messages", "records", "data", "items"):
            if k in x:
                try: return first_offset(x[k])
                except LookupError: pass
        for v in x.values():
            try: return first_offset(v)
            except LookupError: pass
    raise LookupError

topics = get("/topics")
topics = topics.get("topics", topics) if isinstance(topics, dict) else topics
topic = next((t for t in topics if "compressed" in str(t)), None)
if not topic:
    raise RuntimeError(f"no compressed topic found; topics={topics}")

resp = get(f"/topics/{topic}/partitions/0/messages", {"offset": 10, "count": 1})
got = first_offset(resp)
assert int(got) == 10, f"bug present: got offset {got!r}, expected 10"