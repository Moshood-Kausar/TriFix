import os, requests

b = os.environ["BASE_URL"].rstrip("/")
a = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
xml = b'''<?xml version="1.0" encoding="UTF-8"?><definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" targetNamespace="test"><process id="miProcess" isExecutable="true"><startEvent id="start"/><sequenceFlow id="f1" sourceRef="start" targetRef="miSub"/><subProcess id="miSub"><multiInstanceLoopCharacteristics isSequential="false"><loopCardinality>3</loopCardinality></multiInstanceLoopCharacteristics><startEvent id="subStart"/><sequenceFlow id="f2" sourceRef="subStart" targetRef="task"/><userTask id="task"/><sequenceFlow id="f3" sourceRef="task" targetRef="subEnd"/><endEvent id="subEnd"/></subProcess><sequenceFlow id="f4" sourceRef="miSub" targetRef="end"/><endEvent id="end"/></process></definitions>'''

r = requests.post(b + "/repository/deployments", files={"file": ("mi.bpmn20.xml", xml, "text/xml")}, auth=a)
if r.status_code in (401, 403, 404, 405) or r.status_code not in (200, 201): raise RuntimeError(f"deploy failed: {r.status_code} {r.text[:200]}")
try: j = r.json()
except Exception: raise RuntimeError(f"deploy response not json: {r.status_code} {r.text[:200]}")
if not isinstance(j, dict) or "id" not in j: raise RuntimeError(f"deploy response missing id, keys={list(j) if isinstance(j, dict) else type(j)}")

r = requests.post(b + "/runtime/process-instances", json={"processDefinitionKey": "miProcess"}, auth=a)
if r.status_code in (401, 403, 404, 405) or r.status_code not in (200, 201): raise RuntimeError(f"start failed: {r.status_code} {r.text[:200]}")
try: j = r.json()
except Exception: raise RuntimeError(f"start response not json: {r.status_code} {r.text[:200]}")
pid = j.get("id") or j.get("processInstanceId")
if not pid: raise RuntimeError(f"start response missing id, keys={list(j) if isinstance(j, dict) else type(j)}")

r = requests.delete(f"{b}/runtime/process-instances/{pid}", auth=a)
if r.status_code in (401, 403, 404, 405) or r.status_code not in (200, 204): raise RuntimeError(f"delete failed: {r.status_code} {r.text[:200]}")

r = requests.get(b + "/history/historic-variable-instances", params={"processInstanceId": pid, "size": 500}, auth=a)
if r.status_code in (401, 403, 404, 405): raise RuntimeError(f"history endpoint missing/auth: {r.status_code} {r.text[:200]}")
assert r.status_code == 200, f"bug present: got {r.status_code}, body={r.text[:200]}"
try: j = r.json()
except Exception: raise RuntimeError(f"history response not json: {r.status_code} {r.text[:200]}")
d = j.get("data")
if not isinstance(d, list) or not d: raise RuntimeError(f"history response missing data list, keys={list(j) if isinstance(j, dict) else type(j)}")
if not isinstance(d[0], dict) or "variableName" not in d[0]: raise RuntimeError(f"history items missing variableName, keys={list(d[0]) if d else None}")
names = {i["variableName"] for i in d if isinstance(i, dict) and "variableName" in i}
assert {"nrOfActiveInstances", "nrOfCompletedInstances"} <= names, f"bug present: got names={names}"