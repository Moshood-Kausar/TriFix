import os, uuid, time, requests

B = os.environ["BASE_URL"].rstrip("/")
A = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
def req(m, p, **k): return requests.request(m, B + p, auth=A, timeout=10, **k)

key = "movebug" + uuid.uuid4().hex[:8]
xml = '''<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:flowable="http://flowable.org/bpmn" targetNamespace="http://example.com">
  <process id="%s" isExecutable="true">
    <startEvent id="start"/><sequenceFlow id="f1" sourceRef="start" targetRef="task"/>
    <serviceTask id="task" flowable:asyncBefore="true" flowable:failedJobRetryTimeCycle="R0/PT0S" flowable:expression="${'abc'.substring(5)}"/>
    <sequenceFlow id="f2" sourceRef="task" targetRef="end"/><endEvent id="end"/>
  </process>
</definitions>''' % key

r = req("post", f"/repository/deployments?deploymentKey={key}", files={"file": (f"{key}.bpmn20.xml", xml, "text/xml")})
if r.status_code >= 300: raise RuntimeError(f"deploy failed: {r.status_code} {r.text[:200]!r}")
s = req("post", "/runtime/process-instances", json={"processDefinitionKey": key})
if s.status_code >= 300: raise RuntimeError(f"start failed: {s.status_code} {s.text[:200]!r}")
pid = s.json().get("id")
if not pid: raise RuntimeError(f"missing process instance id, keys={list(s.json())}")
time.sleep(0.2)

dj = req("get", f"/management/deadletter-jobs?processInstanceId={pid}")
if dj.status_code >= 300: raise RuntimeError(f"deadletter query failed: {dj.status_code} {dj.text[:200]!r}")
jobs = dj.json().get("data") or []
if not jobs:
    j = req("get", f"/management/jobs?processInstanceId={pid}")
    if j.status_code >= 300: raise RuntimeError(f"job query failed: {j.status_code} {j.text[:200]!r}")
    data = j.json().get("data") or []
    if not data: raise RuntimeError(f"no job found, deadletter_keys={list(dj.json())}, job_keys={list(j.json())}")
    jid = data[0].get("id")
    if not jid: raise RuntimeError(f"job missing id, keys={list(data[0])}")
    req("post", f"/management/jobs/{jid}")
    time.sleep(0.2)
    dj = req("get", f"/management/deadletter-jobs?processInstanceId={pid}")
    if dj.status_code >= 300: raise RuntimeError(f"deadletter requery failed: {dj.status_code} {dj.text[:200]!r}")
    jobs = dj.json().get("data") or []
if not jobs: raise RuntimeError(f"no deadletter job created, keys={list(dj.json())}")
jid = jobs[0].get("id")
if not jid: raise RuntimeError(f"deadletter job missing id, keys={list(jobs[0])}")

m = req("post", f"/management/deadletter-jobs/{jid}", json={"action": "move"})
assert m.status_code < 300, f"bug present: moving deadletter job {jid} failed with {m.status_code}, body={m.text[:200]!r}"
aft = req("get", f"/management/deadletter-jobs?processInstanceId={pid}")
if aft.status_code >= 300: raise RuntimeError(f"deadletter post-move query failed: {aft.status_code} {aft.text[:200]!r}")
ids = [x.get("id") for x in (aft.json().get("data") or [])]
assert jid not in ids, f"bug present: deadletter job {jid} still present after move, got {ids}"