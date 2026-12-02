import os, time, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
def u(p): return p if p.startswith("http") else base + p
def j(r, label):
    try: d = r.json()
    except Exception as e: raise RuntimeError(f"{label}: status={r.status_code}, body={r.text[:200]!r}") from e
    if not isinstance(d, dict): raise RuntimeError(f"{label}: status={r.status_code}, got={type(d).__name__}")
    return d

r = requests.get(u("/api/v2/workflow_approvals/?page_size=200"), auth=auth); before = j(r, "before approvals")
old = {x.get("id") for x in before.get("results", []) if isinstance(x, dict)}
r = requests.get(u("/api/v2/organizations/?page_size=1"), auth=auth); orgs = j(r, "org list")
org = orgs["results"][0] if orgs.get("results") else None
if not org:
    r = requests.post(u("/api/v2/organizations/"), auth=auth, json={"name": f"bug-org-{uuid.uuid4().hex}"})
    org = j(r, "org create")
    if r.status_code >= 300 or "id" not in org: raise RuntimeError(f"org create failed: status={r.status_code}, keys={list(org.keys())}")
name = f"bug-wf-{uuid.uuid4().hex}"
r = requests.post(u("/api/v2/workflow_job_templates/"), auth=auth, json={"name": name, "organization": org["id"]}); wjt = j(r, "wjt create")
if r.status_code >= 300 or "id" not in wjt: raise RuntimeError(f"wjt create failed: status={r.status_code}, keys={list(wjt.keys())}")
r = requests.post(u("/api/v2/workflow_job_template_nodes/"), auth=auth, json={"workflow_job_template": wjt["id"], "identifier": "approve", "approval_node": {"name": name, "description": name, "timeout": 1}}); node = j(r, "node create")
if r.status_code >= 300 or "id" not in node: raise RuntimeError(f"node create failed: status={r.status_code}, keys={list(node.keys())}")
r = requests.post(u(f"/api/v2/workflow_job_templates/{wjt['id']}/launch/"), auth=auth); launch = j(r, "launch")
if r.status_code >= 300: raise RuntimeError(f"launch failed: status={r.status_code}, keys={list(launch.keys())}")
time.sleep(1.5)
r = requests.get(u("/api/v2/workflow_approvals/?page_size=200"), auth=auth); after = j(r, "after approvals")
new = [x for x in after.get("results", []) if isinstance(x, dict) and x.get("id") not in old]
job_id = launch.get("workflow_job") or launch.get("id")
if not new and job_id:
    r = requests.get(u(f"/api/v2/workflow_jobs/{job_id}/"), auth=auth); job = j(r, "workflow job")
    relj = job.get("related") if isinstance(job.get("related"), dict) else {}
    if relj.get("workflow_approvals"):
        r = requests.get(u(relj["workflow_approvals"]), auth=auth); lst = j(r, "job approvals")
        new = [x for x in lst.get("results", []) if isinstance(x, dict)]
if not new: raise RuntimeError(f"no new workflow approval: status={r.status_code}, keys={list(after.keys())}, count={after.get('count')}")
app = new[0]; rel = app.get("related") if isinstance(app.get("related"), dict) else {}
if rel.get("approve"):
    rr = requests.post(u(rel["approve"]), auth=auth)
    if rr.status_code >= 300: raise RuntimeError(f"approve failed: status={rr.status_code}, body={rr.text[:200]!r}")
del_url = app.get("url") or f"/api/v2/workflow_approvals/{app['id']}/"
r = requests.delete(u(del_url), auth=auth)
assert r.status_code < 300, f"bug present: DELETE {del_url} got {r.status_code}, body={r.text[:200]!r}"