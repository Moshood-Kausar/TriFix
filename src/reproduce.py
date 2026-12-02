# Step 1: write and run a reproduction script; result FAIL, PASS or NONE.
import argparse, json, os, subprocess, sys, tempfile
import requests
from cases import report_text, spec_summary
from llm import complete, extract_code, extract_json

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_ATTEMPTS = 3
TIMEOUT_S = 90
PROBE_CHARS = 3500


def _prompt(name):
    with open(os.path.join(HERE, "prompts", name)) as f:
        return f.read()


def _split_auth(auth):
    # 'user:password' -> (user, password); None/'' or a header login -> None
    if not auth or isinstance(auth, dict):
        return None
    user, _, password = auth.partition(":")
    return user, password


def _auth_headers(auth):
    # A header login -> {header: value, ...}; else {}
    if not isinstance(auth, dict):
        return {}
    return dict(auth["headers"]) if "headers" in auth else {auth["header"]: auth["value"]}


def auth_env(auth):
    # Environment variables that carry the login to a script (never the prompt)
    if isinstance(auth, dict):
        h = _auth_headers(auth)
        if len(h) > 1:
            return {"AUTH_HEADERS": json.dumps(h)}
        (name, value), = h.items()
        return {"AUTH_HEADER": name, "AUTH_TOKEN": value}
    if _split_auth(auth):
        user, password = _split_auth(auth)
        return {"AUTH_USER": user, "AUTH_PASSWORD": password}
    return {}


AUTH_NOTE = ("\n## Access\nThe service requires HTTP Basic authentication on every request. The credentials are "
             "in the environment variables AUTH_USER and AUTH_PASSWORD; pass them on each call, e.g. "
             "`requests.get(url, auth=(os.environ[\"AUTH_USER\"], os.environ[\"AUTH_PASSWORD\"]))`. "
             "A 401/403 response means the credentials were not sent, not that the bug is present.\n")

AUTH_NOTE_HEADER = ("\n## Access\nThe service requires an API key on every request, sent as an HTTP header. The header "
                    "name is in the environment variable AUTH_HEADER and the key in AUTH_TOKEN; send it on each call, "
                    "e.g. `requests.get(url, headers={os.environ[\"AUTH_HEADER\"]: os.environ[\"AUTH_TOKEN\"]})`. "
                    "A 401/403 response means the key was not sent, not that the bug is present.\n")


AUTH_NOTE_HEADERS = ("\n## Access\nThe service requires a login on every request, sent as several HTTP headers. "
                     "They are in the environment variable AUTH_HEADERS as a JSON object of header names to values; "
                     "send them on each call, e.g. `requests.get(url, headers=json.loads(os.environ[\"AUTH_HEADERS\"]))`. "
                     "A 401/403 response means the login was not sent, not that the bug is present.\n")


def _auth_note(auth):
    if not auth:
        return ""
    if isinstance(auth, dict):
        return AUTH_NOTE_HEADERS if len(_auth_headers(auth)) > 1 else AUTH_NOTE_HEADER
    return AUTH_NOTE


def _services_note(services):
    if not services:
        return ""
    lines = "\n".join(f"- {name} = {url}" for name, url in services.items())
    return ("\n## Deployment\nThe service runs as several components. BASE_URL is the main one; each component's URL "
            f"is also in an environment variable of the same name:\n{lines}\n"
            "Use the component the reported request goes to.\n")


def _run_script(script, base_url, auth=None, services=None):
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(script)
        path = f.name
    env = dict(os.environ, BASE_URL=base_url.rstrip("/"), **{k: v.rstrip("/") for k, v in (services or {}).items()})
    env.update(auth_env(auth))
    try:
        p = subprocess.run([sys.executable, "-I", path], env=env, capture_output=True,
                           text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return "ERROR", "script timed out after %ds" % TIMEOUT_S
    finally:
        os.unlink(path)
    err = (p.stderr or "")[-3000:]
    if p.returncode == 0:
        return "PASS", (p.stdout or "")[-1000:]
    if "AssertionError" in err:
        return "FAIL", err.strip().splitlines()[-1]
    return "ERROR", err


def _probe(base_url, path, auth=None):
    # Fetch one GET and return a compact, truncated view of the response
    url = base_url.rstrip("/") + "/" + path.lstrip("/")
    try:
        r = requests.get(url, timeout=15, auth=_split_auth(auth), headers=_auth_headers(auth))
    except requests.RequestException as e:
        return f"GET {path} -> request error: {e}"
    head = f"GET {path} -> HTTP {r.status_code}, content-type {r.headers.get('content-type', '?')}\n"
    try:
        j = r.json()
    except ValueError:
        return head + (r.text or "")[:PROBE_CHARS]
    if isinstance(j, list):  # describe the array in words; don't invent wrapper keys the script might use
        head += f"The response body is a JSON array of {len(j)} item(s)." + (" First item:\n" if j else "\n")
        view = j[0] if j else None
    else:
        view = j
    s = json.dumps(view, ensure_ascii=False, indent=1) if view is not None else ""
    if len(s) > PROBE_CHARS:
        s = s[:PROBE_CHARS] + "\n... (truncated)"
    return head + s


def reproduce(project, issue, base_url, strip_issue_number=False, log=None, auth=None, services=None,
              max_attempts=MAX_ATTEMPTS):
    # Returns dict(outcome, script, attempts, detail, probe, history)
    rep = report_text(project, issue, strip_issue_number)
    spec = spec_summary(project, issue)
    base = (f"## Bug report\n{rep}\n\n## API specification (summary)\n{spec}\n"
            + _auth_note(auth) + _services_note(services))

    # phase (a): one probe
    probe_text = ""
    try:
        choice = extract_json(complete(_prompt("probe.txt"), base))
        if choice.get("path"):
            probe_text = _probe(base_url, choice["path"], auth)
            if log:
                log(f"  probe {choice['path']}: {probe_text.splitlines()[0]}")
    except Exception as e:  # probe is best-effort
        if log:
            log(f"  probe skipped: {e}")

    user = base + (f"\n## Sample response from the running service\n```\n{probe_text}\n```\n" if probe_text else "")

    # phase (b): write + run, with error feedback
    history, script, feedback = [], None, None
    for attempt in range(1, max_attempts + 1):
        prompt = user if feedback is None else (
            user + f"\n## Your previous script failed before reaching its assertion\n"
                   f"```python\n{script}\n```\nError:\n```\n{feedback}\n```\n"
                   f"Fix the script. Only use an assertion for the reported behaviour itself.")
        script = extract_code(complete(_prompt("reproduce.txt"), prompt))
        outcome, detail = _run_script(script, base_url, auth, services)
        history.append({"attempt": attempt, "outcome": outcome, "detail": detail, "script": script})
        if log:
            log(f"  reproduce attempt {attempt}: {outcome} — {detail.splitlines()[-1] if detail else ''}")
        if outcome in ("FAIL", "PASS"):
            return {"outcome": outcome, "script": script, "attempts": attempt, "detail": detail,
                    "probe": probe_text, "history": history}
        feedback = detail
    return {"outcome": "NONE", "script": script, "attempts": max_attempts, "detail": feedback,
            "probe": probe_text, "history": history}


def rerun(script, base_url, auth=None, services=None):
    # Run an already-generated script against another deployment (fail-to-pass check)
    return _run_script(script, base_url, auth, services)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("issue", type=int)
    ap.add_argument("--url", help="base URL incl. base path (default: from deploy.SERVICES)")
    ap.add_argument("--strip-issue-number", action="store_true")
    ap.add_argument("--auth", help="user:password for HTTP Basic auth (default: from deploy.SERVICES)")
    ap.add_argument("--attempts", type=int, default=MAX_ATTEMPTS,
                    help=f"max scripts to try, each retry seeing the previous error (default {MAX_ATTEMPTS})")
    a = ap.parse_args()
    from deploy import service_info
    info = service_info(a.project, a.issue)
    url = a.url or info["url"]
    if not url:
        raise SystemExit(f"no URL known for {a.project}; pass --url")
    r = reproduce(a.project, a.issue, url, a.strip_issue_number, log=print,
                  auth=a.auth or info["auth"], services=info["services"], max_attempts=a.attempts)
    print("\n=== script ===\n" + r["script"])
    print(f"\n=== outcome: {r['outcome']} (after {r['attempts']} attempt(s)) ===\n{r['detail']}")
