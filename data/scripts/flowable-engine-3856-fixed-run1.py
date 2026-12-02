import os, requests

B = os.environ["BASE_URL"].rstrip("/")
A = (os.environ["AUTH_USER"], os.environ["AUTH_PASSWORD"])
UUID = "201d919d-9974-4813-8628-ae815f311678"
BPMN = """<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" targetNamespace="Examples">
  <process id="uuidProc" isExecutable="true">
    <startEvent id="start"/><endEvent id="end"/>
    <sequenceFlow id="f1" sourceRef="start" targetRef="end"/>
  </process>
</definitions>"""

def js(r):
    try: return r.json()
    except Exception: raise RuntimeError(f"{r.request.method} {r.request.url} -> {r.status_code}, non-JSON {r.text[:200]!r}")

r = requests.post(f"{B}/repository/deployments", params={"deploymentName": "uuid-bug"},
                  files={"file": ("uuid.bpmn20.xml", BPMN, "application/xml")}, auth=A)
if r.status_code not in (200, 201): raise RuntimeError(f"deploy failed: {r.status_code} {r.text[:200]!r}")

r = requests.post(f"{B}/runtime/process-instances",
                  json={"processDefinitionKey": "uuidProc",
                        "variables": [{"name": "animalId", "value": UUID, "type": "uuid"}]},
                  auth=A)
if r.status_code not in (200, 201): raise RuntimeError(f"start failed: {r.status_code} {r.text[:200]!r}")
start = js(r); pid = start.get("id") or start.get("processInstanceId")
if not pid: raise RuntimeError(f"no process instance id in keys={list(start)}")

r = requests.post(f"{B}/query/historic-variable-instances",
                  json={"processInstanceId": pid, "start": 0, "size": 50}, auth=A)
if r.status_code != 200: raise RuntimeError(f"query failed: {r.status_code} {r.text[:200]!r}")
res = js(r); data = res.get("data")
if not isinstance(data, list): raise RuntimeError(f"missing data list, keys={list(res)}")

for item in data:
    var = item.get("variable") if isinstance(item, dict) else None
    if var and var.get("name") == "animalId":
        got = var.get("value")
        assert got == UUID, f"bug present: got {got!r}, expected {UUID!r}"
        break
else:
    raise RuntimeError(f"animalId not found; first item keys={list(data[0]) if data else list(res)}")