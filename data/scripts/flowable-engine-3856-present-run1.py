import os, uuid, requests

base = os.environ["BASE_URL"].rstrip("/")
auth = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
s = requests.Session(); s.auth = auth

key = f"uuidBug{uuid.uuid4().hex[:8]}"
xml = f'<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" targetNamespace="http://example.com"><process id="{key}" isExecutable="true"><startEvent id="start"/><sequenceFlow id="f1" sourceRef="start" targetRef="end"/><endEvent id="end"/></process></definitions>'
r = s.post(f"{base}/repository/deployments", params={"deploymentName": f"uuid-bug-{key}"}, files={"file": ("uuid-bug.bpmn20.xml", xml, "text/xml")})
if r.status_code not in (200, 201):
    raise RuntimeError(f"deploy failed {r.status_code}: {r.text[:200]}")

expected = str(uuid.uuid4())
r = s.post(f"{base}/runtime/process-instances", json={"processDefinitionKey": key, "variables": [{"name": "animalId", "type": "uuid", "value": expected}]})
if r.status_code not in (200, 201):
    raise RuntimeError(f"start failed {r.status_code}: {r.text[:200]}")
j = r.json() if r.content else {}
pid = j.get("id") or j.get("processInstanceId")
if not pid:
    raise RuntimeError(f"start response missing id; keys={list(j) if isinstance(j, dict) else type(j)}")

h = s.post(f"{base}/query/historic-variable-instances", json={"processInstanceId": pid, "variableName": "animalId"})
if h.status_code != 200:
    raise RuntimeError(f"historic query failed {h.status_code}: {h.text[:200]}")
hj = h.json()
data = hj.get("data") if isinstance(hj, dict) else None
item = next((x for x in (data or []) if x.get("variable", {}).get("name") == "animalId"), None)
if item is None:
    raise RuntimeError(f"animalId not found; keys={list(hj) if isinstance(hj, dict) else type(hj)}")
got = item.get("variable", {}).get("value")
assert got == expected, f"bug present: got {got!r}, expected {expected!r}"