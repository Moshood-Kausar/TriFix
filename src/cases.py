# Bug reports, API specification summaries and benchmark metadata.
import csv, json, os, re, glob
import requests

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Defects4REST lives inside trifix/ (fallback: the old ~/projects/Defects4REST); D4R_ROOT overrides.
D4R_ROOT = os.path.expanduser(os.environ.get("D4R_ROOT") or next(
    (p for p in (os.path.join(HERE, "Defects4REST"), "~/projects/Defects4REST")
     if os.path.isdir(os.path.expanduser(p))), os.path.join(HERE, "Defects4REST")))
REPORT_CACHE = os.path.join(HERE, "data", "reports")


def meta(project, issue):
    path = os.path.join(D4R_ROOT, "defects4rest", "data", "defect_data", f"{project.lower()}_info.csv")
    with open(path, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            if r["issue_no"] == str(issue):
                return {
                    "project": project.lower(),
                    "issue": int(issue),
                    "issue_url": r["issue_url"],
                    "buggy_sha": r["buggy_sha"],
                    "patch_shas": [s.strip() for s in re.split(r"[|;,\s]+", r["patch_sha"]) if s.strip()],
                    "patched_files": [s.strip() for s in r["patched_files"].split("|") if s.strip()],
                    "title_csv": r["title"],
                }
    raise KeyError(f"{project}#{issue} not in {path}")


def report(project, issue):
    # Issue title and body as the reporter wrote them
    os.makedirs(REPORT_CACHE, exist_ok=True)
    cache = os.path.join(REPORT_CACHE, f"{project.lower()}-{issue}.json")
    if os.path.exists(cache):
        with open(cache) as f:
            return json.load(f)
    url = meta(project, issue)["issue_url"]
    m = re.match(r"https://github.com/([^/]+)/([^/]+)/issues/(\d+)", url)
    if not m:
        raise ValueError(f"not a GitHub issue URL: {url}")
    owner, repo, num = m.groups()
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    r = requests.get(f"https://api.github.com/repos/{owner}/{repo}/issues/{num}", headers=headers, timeout=30)
    r.raise_for_status()
    j = r.json()
    rep = {"title": j["title"], "body": j.get("body") or "", "url": url, "number": int(num)}
    with open(cache, "w") as f:
        json.dump(rep, f, indent=1, ensure_ascii=False)
    return rep


def report_text(project, issue, strip_issue_number=False):
    rep = report(project, issue)
    t = f"Title: {rep['title']}\n\n{rep['body']}"
    if strip_issue_number:
        t = re.sub(r"#\d+", "#<n>", t)
    return t


def spec_path(project, issue):
    # folder names keep the repo's capitals (bug_replication/enviroCar-server/enviroCar-server#45): match
    # them case-insensitively. Only the spec files are read here, never the README.
    root = os.path.join(D4R_ROOT, "bug_replication")
    proj = next((n for n in os.listdir(root) if n.lower() == project.lower()), project.lower())
    sub = os.path.join(root, proj)
    case = next((n for n in (os.listdir(sub) if os.path.isdir(sub) else [])
                 if n.lower() == f"{project.lower()}#{issue}"), f"{project.lower()}#{issue}")
    d = os.path.join(sub, case)
    hits = glob.glob(os.path.join(d, "*_spec.json")) + glob.glob(os.path.join(d, "*_spec.y*ml"))
    return hits[0] if hits else None


def spec_base_path(project, issue):
    # The base path the spec's paths are relative to: Swagger 2 `basePath`, else the path part of OpenAPI 3 ...
    from urllib.parse import urlparse
    p = spec_path(project, issue)
    if not p:
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    try:
        if p.endswith(".json"):
            doc = json.loads(raw)
        else:
            import yaml
            doc = yaml.safe_load(raw)
    except Exception:
        return None
    base = doc.get("basePath") or ""
    if base.strip("/") == "" and doc.get("servers"):
        base = urlparse(doc["servers"][0].get("url", "")).path
    base = "/" + base.strip("/")
    return None if base == "/" else base


def spec_summary(project, issue, max_chars=14000):
    # A compact view of the OpenAPI spec: every path+method with its summary and parameter names
    p = spec_path(project, issue)
    if not p:
        return "(no API specification available)"
    with open(p, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    try:
        if p.endswith(".json"):
            doc = json.loads(raw)
        else:
            import yaml  # pip install pyyaml
            doc = yaml.safe_load(raw)
    except Exception:
        return raw[:max_chars]
    lines = []
    servers = doc.get("servers") or []
    if servers:
        lines.append("servers: " + ", ".join(s.get("url", "") for s in servers))
    if doc.get("basePath"):
        lines.append(f"basePath: {doc['basePath']}")
    for path, ops in (doc.get("paths") or {}).items():
        for method, op in (ops or {}).items():
            if method.lower() not in ("get", "post", "put", "patch", "delete"):
                continue
            params = [f"{q.get('name')}({q.get('in')})" for q in (op or {}).get("parameters", []) if isinstance(q, dict)]
            body = " +body" if (op or {}).get("requestBody") else ""
            lines.append(f"{method.upper()} {path}  {(op or {}).get('summary') or ''}  [{', '.join(params)}]{body}")
    out = "\n".join(lines)
    return out[:max_chars]


if __name__ == "__main__":
    import sys
    p, i = sys.argv[1], int(sys.argv[2])
    print(json.dumps(meta(p, i), indent=1))
    print("---- report ----")
    print(report_text(p, i))
    print("---- spec summary (first 40 lines) ----")
    print("\n".join(spec_summary(p, i).splitlines()[:40]))
