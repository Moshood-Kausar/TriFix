import os, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
h = {os.environ["AUTH_HEADER"]: os.environ["AUTH_TOKEN"]}

slug = "bug-" + uuid.uuid4().hex[:8]
tag = requests.post(f"{base}/api/extras/tags/", headers=h,
                    json={"name": slug, "slug": slug, "color": "ff0000"})
if tag.status_code not in (200, 201):
    raise RuntimeError(f"tag create failed: {tag.status_code}, body={tag.text[:200]!r}")
tag_obj = tag.json()
tag_id = tag_obj.get("id")
if tag_id is None:
    raise RuntimeError(f"tag create response missing id; keys={list(tag_obj.keys())}")

mac = "02:" + ":".join(uuid.uuid4().hex[:10][i:i+2] for i in range(0, 10, 2))
resp = requests.post(f"{base}/api/ipam/mac-addresses/", headers=h,
                     json={"address": mac, "tags": [tag_id]})
assert resp.status_code in (200, 201), (
    f"bug present: POST /api/ipam/mac-addresses/ returned {resp.status_code}, body={resp.text[:200]!r}"
)
obj = resp.json()
if "tags" not in obj:
    raise RuntimeError(f"mac create response missing tags; keys={list(obj.keys())}")
assert any(t.get("id") == tag_id or t.get("slug") == slug for t in obj["tags"]), (
    f"bug present: POST response tags={obj['tags']!r}"
)

mac_id = obj.get("id")
if mac_id is None:
    raise RuntimeError(f"mac create response missing id; keys={list(obj.keys())}")
got = requests.get(f"{base}/api/ipam/mac-addresses/{mac_id}/", headers=h)
assert got.status_code == 200, (
    f"bug present: GET detail returned {got.status_code}, body={got.text[:200]!r}"
)
tags = got.json().get("tags")
if tags is None:
    raise RuntimeError(f"mac detail missing tags; keys={list(got.json().keys())}")
assert any(t.get("id") == tag_id or t.get("slug") == slug for t in tags), (
    f"bug present: retrieved tags={tags!r}"
)