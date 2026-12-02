import os, uuid, time, requests

auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
base = os.environ["BASE_URL"].rstrip("/")
key = "mi_" + uuid.uuid4().hex[:8]
xml = f'''<?xml version="1.0" encoding="UTF-8"?><definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" targetNamespace="http://example"><process id="{key}" isExecutable="true"><startEvent id="start"/><sequenceFlow id="f1" sourceRef="start" targetRef="mi"/><subProcess id="mi"><multiInstanceLoopCharacteristics isSequential="false"><loopCardinality>3</loopCardinality></multiInstanceLoopCharacteristics><startEvent id="ss"/><sequenceFlow id="sf1" sourceRef="ss" targetRef="ut"/><userTask id="ut"/><sequenceFlow id="sf2" sourceRef="ut" targetRef="se"/><endEvent id="se"/></subProcess><sequenceFlow id="f2" sourceRef="mi" targetRef="end"/><endEvent id="end"/></process></definitions>'''

r = requests.post(f"{base}/repository/deployments", auth=auth, data={"deploymentName": "mi-bug"}, files={"file": ("model.bpmn20.xml", xml.encode(), "application/xml")})
if r.status_code not in (200, 201): raise RuntimeError(f"deploy failed: {r.status_code} {r.text[:200]!r}")
r = requests.post(f"{base}/runtime/process-instances", auth=auth, json={"processDefinitionKey": key})
if r.status_code not in (200, 201): raise RuntimeError(f"start failed: {r.status_code} {r.text[:200]!r}")
try: j = r.json()
except Exception as e: raise RuntimeError(f"start response not JSON: {e}: {r.text[:200]!r}")
pid = j.get("id") or j.get("processInstanceId")
if not pid: raise RuntimeError(f"start response missing id, keys={list(j.keys())}")

r = requests.get(f"{base}/runtime/tasks", auth=auth, params={"processInstanceId": pid, "size": 50})
if r.status_code != 200: raise RuntimeError(f"tasks query failed: {r.status_code} {r.text[:200]!r}")
j = r.json(); tasks = j.get("data") or []
if not tasks: raise RuntimeError(f"expected multi-instance tasks, got 0, keys={list(j.keys())}")
if len(tasks) > 1:
    tid = tasks[0].get("id")
    if not tid: raise RuntimeError(f"task missing id, sample_keys={list(tasks[0].keys())}")
    r = requests.post(f"{base}/runtime/tasks/{tid}", auth=auth, json={"action": "complete"})
    if r.status_code == 404: raise RuntimeError(f"task complete endpoint missing: {r.status_code} {r.text[:200]!r}")
    time.sleep(0.2)

r = requests.get(f"{base}/history/historic-variable-instances", auth=auth, params={"processInstanceId": pid, "size": 500})
if r.status_code != 200: raise RuntimeError(f"pre-delete history query failed: {r.status_code} {r.text[:300]!r}")
if "nrOfActiveInstances" not in r.text and "nrOfCompletedInstances" not in r.text:
    raise RuntimeError(f"expected MI historic vars before delete, body={r.text[:300]!r}")

r = requests.delete(f"{base}/runtime/process-instances/{pid}", auth=auth)
if r.status_code == 404: raise RuntimeError(f"delete endpoint/process missing: {r.status_code} {r.text[:200]!r}")
time.sleep(0.2)

r = requests.get(f"{base}/runtime/process-instances/{pid}", auth=auth)
if r.status_code == 200: raise RuntimeError(f"delete did not remove instance, body={r.text[:200]!r}")
if r.status_code != 404: raise RuntimeError(f"unexpected process lookup status after delete: {r.status_code} {r.text[:200]!r}")

r = requests.get(f"{base}/history/historic-variable-instances", auth=auth, params={"processInstanceId": pid, "size": 500})
assert r.status_code == 200, f"bug present: got {r.status_code}, expected 200; body={r.text[:300]!r}"