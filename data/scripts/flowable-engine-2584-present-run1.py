import os, time, requests

b = os.environ["BASE_URL"].rstrip("/")
a = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
s = requests.Session(); s.auth = a
r = s.get(b + "/management/jobs")
jr = r.json(); items = jr.get("data")
if items is None: raise RuntimeError(f"jobs keys: {list(jr)}")
xml = b'''<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:flowable="http://flowable.org/bpmn" targetNamespace="x"><process id="moveBug" isExecutable="true"><startEvent id="s"/><sequenceFlow id="f1" sourceRef="s" targetRef="t"/><serviceTask id="t" flowable:async="true" flowable:failedJobRetryTimeCycle="R0/PT0S" flowable:class="no.such.Clazz"/><sequenceFlow id="f2" sourceRef="t" targetRef="e"/><endEvent id="e"/></process></definitions>'''
d = s.post(b + "/repository/deployments", params={"deploymentName": "moveBug"}, files={"file": ("moveBug.bpmn20.xml", xml, "text/xml")})
if d.status_code not in (200, 201): raise RuntimeError(f"deploy {d.status_code}: {d.text[:120]}")
st = s.post(b + "/runtime/process-instances", json={"processDefinitionKey": "moveBug"})
if st.status_code not in (200, 201): raise RuntimeError(f"start {st.status_code}: {st.text[:120]}")
pid = st.json().get("id") or st.json().get("processInstanceId")
if not pid: raise RuntimeError(f"start keys: {list(st.json())}")
jid = None
for _ in range(10):
    lj = s.get(b + "/management/jobs")
    if lj.status_code != 200: raise RuntimeError(f"jobs {lj.status_code}: {lj.text[:120]}")
    ljr = lj.json(); items = ljr.get("data")
    if items is None: raise RuntimeError(f"job keys: {list(ljr)}")
    job = next((x for x in items if x.get("id") and x.get("processInstanceId") == pid), None)
    if job: jid = job["id"]; break
    time.sleep(0.2)
if not jid: raise RuntimeError(f"no job created for process {pid}; job keys={list(ljr)}")
for _ in range(3):
    s.post(b + f"/management/jobs/{jid}"); s.post(b + f"/management/jobs/{jid}", json={"action": "execute"})
    time.sleep(0.2)
    dl = s.get(b + "/management/deadletter-jobs")
    if dl.status_code != 200: raise RuntimeError(f"deadletter {dl.status_code}: {dl.text[:120]}")
    dlr = dl.json(); items = dlr.get("data")
    if items is None: raise RuntimeError(f"deadletter keys: {list(dlr)}")
    job = next((x for x in items if x.get("id") == jid), None)
    if job: break
if not job: raise RuntimeError(f"no deadletter job after executing {jid}")
m = s.post(b + f"/management/deadletter-jobs/{jid}", json={"action": "move"})
assert 200 <= m.status_code < 300, f"bug present: move rejected for deadletter job {jid}, status={m.status_code}, body={m.text[:120]}"
aft = s.get(b + "/management/deadletter-jobs"); 
if aft.status_code != 200: raise RuntimeError(f"deadletter final {aft.status_code}: {aft.text[:120]}")
aftj = aft.json(); items = aftj.get("data"); 
if items is None: raise RuntimeError(f"deadletter keys: {list(aftj)}")
ids = [x.get("id") for x in items]
assert jid not in ids, f"bug present: job still deadletter after move, ids={ids}"