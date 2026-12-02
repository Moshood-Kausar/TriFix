import os, requests

B = os.environ["BASE_URL"].rstrip("/")
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def get(path, **params):
    r = requests.get(B + path, headers=H, params=params, timeout=10)
    try:
        j = r.json()
    except Exception:
        raise RuntimeError(f"GET {path} -> {r.status_code}, non-JSON")
    return r, j

cands = []
for off in range(0, 800, 40):
    r, j = get("/api/v1/directory", local="false", limit=40, offset=off)
    if r.status_code != 200 or not isinstance(j, list):
        raise RuntimeError(f"/api/v1/directory -> {r.status_code}, keys={list(j) if isinstance(j, dict) else type(j).__name__}")
    cands += [a for a in j if isinstance(a, dict) and "@" in a.get("acct", "") and a.get("id")]
if not cands:
    raise RuntimeError("no remote accounts discovered from /api/v1/directory")

for a in cands:
    r, tags = get(f"/api/v1/accounts/{a['id']}/featured_tags")
    if r.status_code != 200 or not isinstance(tags, list) or not tags:
        continue
    for tag in tags:
        name, last = tag.get("name"), tag.get("last_status_at")
        if not name or last is None:
            raise RuntimeError(f"featured_tags item keys={list(tag)} for {a.get('acct')!r}")
        r, sts = get(f"/api/v1/accounts/{a['id']}/statuses", tagged=name, exclude_reblogs="true", limit=100)
        if r.status_code != 200 or not isinstance(sts, list) or not sts:
            continue
        created = [s.get("created_at") for s in sts if isinstance(s, dict) and s.get("created_at")]
        if not created:
            raise RuntimeError(f"status keys={list(sts[0])} for {a.get('acct')!r} tag {name!r}")
        got, exp = max(created)[:10], str(last)[:10]
        assert got == exp, f"bug present: got {got!r}, expected {exp!r} for {a.get('acct')!r} tag {name!r}"

raise RuntimeError(f"no remote account with usable featured tags found among {len(cands)} candidates")