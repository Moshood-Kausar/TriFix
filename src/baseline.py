import argparse, json, os
from urllib.parse import urlparse
import requests
from cases import report_text, spec_summary
from llm import client, MODEL, EFFORT
from reproduce import _auth_headers

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_TOOL_CALLS = 8

TOOLS = [
    {"type": "function", "function": {
        "name": "http_request",
        "description": "Send an HTTP request to the running service and get the response.",
        "parameters": {"type": "object", "properties": {
            "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
            "path": {"type": "string", "description": "path relative to the service's base URL, which already "
                     "includes the base path from the specification (basePath/servers), e.g. /v2/alpha/MA"},
            "params": {"type": "object", "description": "query parameters", "additionalProperties": True},
            "json_body": {"type": "object", "description": "JSON body for POST/PUT/PATCH", "additionalProperties": True},
        }, "required": ["method", "path"]}}},
    {"type": "function", "function": {
        "name": "finish",
        "description": "Give your final decision.",
        "parameters": {"type": "object", "properties": {
            "decision": {"type": "string", "enum": ["fix", "not_present"]},
            "reason": {"type": "string"},
        }, "required": ["decision", "reason"]}}},
]


def _tools(services):
    # http_request gets a 'component' argument only for multi-component deployments (seaweedfs)
    if not services:
        return TOOLS
    tools = json.loads(json.dumps(TOOLS))
    tools[0]["function"]["parameters"]["properties"]["component"] = {
        "type": "string", "enum": ["BASE_URL", *services],
        "description": "which component of the service to send the request to (default BASE_URL)"}
    return tools


def _http(base_url, args, auth=None, services=None):
    # Send one request. The login (if any) is added here, like TriFix's scripts get it from the environment: the ...
    root = (services or {}).get(args.get("component"), base_url)
    path = "/" + args.get("path", "").lstrip("/")
    # The base URL already ends with the API's base path (e.g. Dolibarr: .../api/index.php). Despite the tool
    # description, the agent sometimes repeats it ("/api/index.php/contracts/93" -> .../api/index.php/api/
    base_path = urlparse(root).path.rstrip("/")
    if base_path and (path == base_path or path.startswith(base_path + "/")):
        path = path[len(base_path):] or "/"
    url = root.rstrip("/") + path
    headers = _auth_headers(auth)  # {} unless a header login (one or several headers)
    basic = tuple((auth or ":").partition(":")[::2]) if auth and not isinstance(auth, dict) else None
    try:
        r = requests.request(args.get("method", "GET"), url, params=args.get("params"),
                             json=args.get("json_body"), timeout=20, auth=basic, headers=headers)
    except requests.RequestException as e:
        return f"request error: {e}"
    head = f"HTTP {r.status_code}, content-type {r.headers.get('content-type', '?')}\n"
    try:
        j = r.json()
    except ValueError:
        return head + (r.text or "")[:3000]
    if isinstance(j, list):
        head += f"The response body is a JSON array of {len(j)} item(s)." + (" First items:\n" if j else "\n")
        j = j[:3]
    return head + json.dumps(j, ensure_ascii=False)[:3000]


def _services_line(services):
    if not services:
        return ""
    return ("\nThe service runs as several components; choose one with the component argument of http_request:\n"
            + "\n".join(f"- {k} = {v}" for k, v in services.items()) + "\n")


def run_baseline(project, issue, base_url, strip_issue_number=False, log=None, auth=None, services=None):
    # user message = FixedBench's "Abstain or Fix" prompt verbatim, {task} = the issue text;
    # system message = only what this environment needs (tools, no file edits, the spec)
    with open(os.path.join(HERE, "prompts", "baseline_abstain_or_fix.txt")) as f:
        user = f.read().replace("{task}", report_text(project, issue, strip_issue_number))
    with open(os.path.join(HERE, "prompts", "baseline_harness.txt")) as f:
        system = (f.read().replace("{max_calls}", str(MAX_TOOL_CALLS))
                  .replace("{spec}", spec_summary(project, issue))) + _services_line(services)
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    kwargs = {"model": MODEL, "tools": _tools(services), "tool_choice": "auto", "reasoning_effort": EFFORT}
    calls, trace = 0, []
    for _ in range(MAX_TOOL_CALLS + 3):
        try:
            resp = client().chat.completions.create(messages=msgs, **kwargs)
        except Exception as e:
            if "reasoning_effort" in str(e) and "reasoning_effort" in kwargs:
                kwargs.pop("reasoning_effort"); continue
            raise
        m = resp.choices[0].message
        msgs.append(m)
        if not m.tool_calls:
            # model answered in prose; nudge it to finish
            msgs.append({"role": "user", "content": "Call the finish tool with your decision."})
            continue
        for tc in m.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            if tc.function.name == "finish":
                decision = "leave_alone" if args.get("decision") == "not_present" else "fix"
                if log:
                    log(f"  baseline: {args.get('decision')} — {args.get('reason', '')}")
                return {"decision": decision, "raw": args.get("decision"), "reason": args.get("reason", ""),
                        "tool_calls": calls, "trace": trace}
            calls += 1
            out = (_http(base_url, args, auth, services) if calls <= MAX_TOOL_CALLS
                   else "tool budget exhausted; call finish now")
            trace.append({"call": args, "result": out[:1500]})
            if log:
                log(f"  baseline {args.get('method')} {args.get('path')} -> {out.splitlines()[0]}")
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out})
    return {"decision": "fix", "raw": "no_finish", "reason": "agent did not finish", "tool_calls": calls, "trace": trace}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("issue", type=int)
    ap.add_argument("--url", help="base URL incl. base path (default: from deploy.SERVICES)")
    ap.add_argument("--auth", help="user:password (default: from deploy.SERVICES)")
    ap.add_argument("--strip-issue-number", action="store_true")
    a = ap.parse_args()
    from deploy import service_info
    info = service_info(a.project, a.issue)
    r = run_baseline(a.project, a.issue, a.url or info["url"], a.strip_issue_number, log=print,
                     auth=a.auth or info["auth"], services=info["services"])
    print(json.dumps(r, indent=1, ensure_ascii=False)[:2500])
