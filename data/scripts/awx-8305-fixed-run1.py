import os, time, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])

def req(m, p, ok=(200, 201, 204), **kw):
    r = requests.request(m, base + p if p.startswith("/") else p, auth=auth, **kw)
    if r.status_code not in ok:
        raise RuntimeError(f"{m} {p} -> {r.status_code}, body={r.text[:200]!r}")
    return r

orgs = req("GET", "/api/v2/organizations/?page_size=1").json()
if "results" not in orgs:
    raise RuntimeError(f"organizations keys={list(orgs)}")
org_id = orgs["results"][0]["id"] if orgs["results"] else req(
    "POST", "/api/v2/organizations/", ok=(201,), json={"name": "wfbug-org-" + uuid.uuid4().hex[:8]}
).json()["id"]

name = "wfbug-" + uuid.uuid4().hex[:8]
opts = req("OPTIONS", "/api/v2/workflow_approval_templates/").json()
post = opts.get("actions", {}).get("POST")
if not post:
    raise RuntimeError(f"workflow_approval_templates keys={list(opts)}")
wat = req("POST", "/api/v2/workflow_approval_templates/", ok=(201,), json={
    k: v for k, v in {"name": name, "description": "bug repro", "organization": org_id, "timeout": 1, "approval_timeout": 1}.items() if k in post
}).json()

wjt = req("POST", "/api/v2/workflow_job_templates/", ok=(201,), json={"name": name, "organization": org_id}).json()
node_opts = req("OPTIONS", "/api/v2/workflow_job_template_nodes/").json().get("actions", {}).get("POST", {})
node = {"workflow_job_template": wjt["id"], "identifier": "id" + uuid.uuid4().hex[:8], "unified_job_template": wat["id"]}
if "all_parents_must_converge" in node_opts:
    node["all_parents_must_converge"] = False
req("POST", "/api/v2/workflow_job_template_nodes/", ok=(201,), json=node)

launch = req("POST", f"/api/v2/workflow_job_templates/{wjt['id']}/launch/", ok=(200, 201), json={}).json()
job_id = launch.get("workflow_job") or launch.get("id")
if not job_id:
    raise RuntimeError(f"launch keys={list(launch)}")
time.sleep(1)

aps = req("GET", "/api/v2/workflow_approvals/?page_size=200").json()
if "results" not in aps:
    raise RuntimeError(f"workflow_approvals keys={list(aps)}")
ap = next((x for x in aps["results"] if x.get("name") == name or str(job_id) in str(x.get("workflow_job"))), None)
if not ap:
    raise RuntimeError(f"no approval; first_keys={list(aps['results'][0].keys()) if aps['results'] else list(aps.keys())}")

req("POST", ap.get("related", {}).get("approve", f"/api/v2/workflow_approvals/{ap['id']}/approve/"), ok=(200, 201, 204), json={})
status = req("GET", f"/api/v2/workflow_approvals/{ap['id']}/").json().get("status")
if status != "approved":
    raise RuntimeError(f"approval status={status!r}")

r = requests.delete(base + f"/api/v2/workflow_approvals/{ap['id']}/", auth=auth)
assert r.status_code in (200, 204), f"bug present: DELETE workflow approval got {r.status_code}, body={r.text[:200]!r}"