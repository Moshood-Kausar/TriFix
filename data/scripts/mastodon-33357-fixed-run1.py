import os, requests

B = os.environ["BASE_URL"].rstrip("/")
H = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

def g(path, **p):
    r = requests.get(B + path, headers=H, params=p)
    if r.status_code != 200:
        raise RuntimeError(f"GET {path} -> {r.status_code}: {r.text[:200]}")
    return r.json()

remote = {}
for q in ["swiftui", "swift", "ios", "macos", "fediverse", "mastodon", "gamedev", "linux", "mastodon.social", "mastodon.online"]:
    for t in ("statuses", "accounts"):
        for off in (0, 20, 40):
            d = g("/api/v2/search", q=q, type=t, resolve="true", limit=20, offset=off)
            if not isinstance(d, dict) or t not in d:
                raise RuntimeError(f"/api/v2/search missing {t}; keys={list(d) if isinstance(d, dict) else type(d).__name__}")
            for x in d[t]:
                a = x.get("account", x)
                if isinstance(a, dict) and "@" in a.get("acct", ""):
                    remote[a["id"]] = a

for a in remote.values():
    r = requests.get(B + f"/api/v1/accounts/{a['id']}/featured_tags", headers=H)
    if r.status_code == 404:
        continue
    if r.status_code != 200:
        raise RuntimeError(f"GET /api/v1/accounts/{a['id']}/featured_tags -> {r.status_code}: {r.text[:200]}")
    tags = r.json()
    if not isinstance(tags, list):
        raise RuntimeError(f"/featured_tags not list for {a.get('acct')}; type={type(tags).__name__}")
    for tag in tags:
        name = tag.get("name")
        if not name:
            continue
        sts = g(f"/api/v1/accounts/{a['id']}/statuses", tagged=name, limit=40, exclude_reblogs="true")
        if not isinstance(sts, list):
            raise RuntimeError(f"/statuses not list for {a.get('acct')} #{name}; type={type(sts).__name__}")
        if not sts:
            continue
        got = (tag.get("last_status_at") or "")[:10]
        exp = max((s.get("created_at") or "")[:10] for s in sts)
        assert got == exp, f"bug present for {a.get('acct')} #{name}: got {got!r}, expected {exp!r}"

raise RuntimeError(f"no remote featured-tag candidate found; remote accounts={len(remote)}")