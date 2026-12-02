# Check by hand that each partly fixed version still shows the bug (uses the benchmark README).
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import argparse, datetime, glob, json, os, re, subprocess, sys, time
import deploy as dp

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTIALS = os.path.join(HERE, "data", "partials.json")
OUT = os.path.join(HERE, "results", "partial_validation.json")
REPL = os.path.join(dp.D4R_ROOT, "..", "bug_replication") if not os.path.isdir(
    os.path.join(dp.D4R_ROOT, "bug_replication")) else os.path.join(dp.D4R_ROOT, "bug_replication")


def readme(project, issue):
    roots = [REPL, os.path.join(HERE, "Defects4REST", "bug_replication")]
    for root in roots:
        for d in glob.glob(os.path.join(root, "*", "*")):
            if (os.path.basename(os.path.dirname(d)).lower() == project.lower()
                    and d.endswith(f"#{issue}")):
                for name in ("README.md", "readme.md", "Readme.md"):
                    if os.path.isfile(os.path.join(d, name)):
                        return os.path.join(d, name)
    return None


def _open_quote(s):
    # True while a ' or " opened in s is not closed yet (command continues on the next line)
    q = None
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and q != "'":
            i += 2
            continue
        if q is None and c in "'\"":
            q = c
        elif c == q:
            q = None
        i += 1
    return q is not None


def curl_commands(text):
    # every curl command in the README, joining backslash continuations and lines inside open quotes
    cmds, cur = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if cur is None:
            line = re.sub(r"^(\$|>|#)\s+", "", line)
            if line.startswith("curl "):
                cur = line
            else:
                continue
        else:
            # inside an open quote the README line break is only wrapping (e.g. "Content-Typ" / "e: ...")
            cur += ("" if _open_quote(cur) else " ") + line
        if cur.endswith("\\"):
            cur = cur[:-1].rstrip()
            continue
        if _open_quote(cur):
            continue
        cmds.append(cur)
        cur = None
    if cur:
        cmds.append(cur)
    return cmds


def for_this_deployment(cmd, base_url):
    # README URLs use the benchmark authors' host:port; send them to this deployment instead,
    # drop "| jq ..." (not installed; the raw JSON is shown), and show status line and headers
    m = re.match(r"(https?://[^/]+)", base_url or "")
    if m:
        cmd = re.sub(r"https?://(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?", m.group(1), cmd)
    cmd = re.sub(r"\s*\|\s*jq\b.*$", "", cmd, flags=re.S)
    return re.sub(r"^curl\s", "curl -i --max-time 60 ", cmd, count=1)


def with_login(cmd, auth):
    # Put this deployment's login values into the README's -H 'Name: value' headers of the same name
    headers = dp_auth_headers(auth)
    for name, value in headers.items():
        cmd = re.sub(rf"""(-H\s+(["']){re.escape(name)}:\s*)[^"']*(\2)""",
                     lambda m: m.group(1) + value + m.group(3), cmd, flags=re.I)
    return cmd


def dp_auth_headers(auth):
    from reproduce import _auth_headers
    return _auth_headers(auth)


def run(cmd):
    try:
        r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=90)
        return (r.stdout or "") + (("\n[stderr] " + r.stderr) if r.stderr.strip() else "")
    except subprocess.TimeoutExpired:
        return "[timeout]"


def load_out():
    return json.load(open(OUT)) if os.path.exists(OUT) else {}


def save_out(d):
    with open(OUT + ".tmp", "w") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(OUT + ".tmp", OUT)


def port_busy_by_lane(project):
    # Our background lanes deploy other projects on 8080; wait for them instead of fighting over the port
    if "8080" not in (dp.SERVICES.get(project, {}).get("url") or ""):
        return False
    r = subprocess.run(["pgrep", "-f", "lane8080"], capture_output=True, text=True)
    return bool(r.stdout.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="substring of the case id")
    ap.add_argument("--no-deploy", action="store_true")
    a = ap.parse_args()
    parts = json.load(open(PARTIALS))
    if a.only:
        parts = [p for p in parts if a.only in p["id"]]
    parts.sort(key=lambda p: ("8080" in (dp.SERVICES.get(p["project"], {}).get("url") or ""), p["id"]))
    results = load_out()
    for p in parts:
        cid, project, issue = p["id"], p["project"], p["issue"]
        print("\n" + "=" * 100 + f"\n{cid}   (omitted: {p.get('omitted')})\n" + "=" * 100)
        rd = readme(project, issue)
        if not rd:
            print(f"no README found for {project}#{issue}; skipped")
            continue
        cmds = curl_commands(open(rd, encoding="utf-8", errors="replace").read())
        print(f"README: {rd}\n{len(cmds)} curl command(s) found")
        info = dp.service_info(project, issue)
        if not a.no_deploy:
            while port_busy_by_lane(project):
                print(f"{time.strftime('%H:%M')} port 8080 in use by a background lane; waiting 2 min ...", flush=True)
                time.sleep(120)
            try:
                info = dp.deploy(project, issue, "custom", repo=os.path.join(HERE, p["repo"]), sha=p["sha"])
            except BaseException as e:  # deploy raises SystemExit on failure
                print(f"deploy failed: {e}")
                results[cid] = {"valid": None, "note": f"deploy failed: {str(e)[:300]}",
                                "date": datetime.date.today().isoformat()}
                save_out(results)
                continue
        cmds = [for_this_deployment(with_login(c, info.get("auth")), info.get("url")) for c in cmds]
        if not cmds:
            cmds = [input("README has no curl command; type the triggering command (or empty to skip): ").strip()]
            cmds = [c for c in cmds if c]
        log = []
        while True:
            log = []
            for c in cmds:
                print(f"\n$ {c}")
                out = run(c)
                print(out[:12000])
                log.append({"cmd": c, "response": out[:12000]})
            ans = input(f"\n{cid}: does this show the BUGGY response the README describes? [y/n/e/r/s] ").strip().lower()
            if ans == "e":
                new = []
                for c in cmds:
                    x = input(f"command (Enter keeps it):\n  {c}\n> ").strip()
                    new.append(x or c)
                cmds = new
                continue
            if ans == "r":
                continue
            break
        if ans in ("y", "n"):
            note = input("note (optional): ").strip()
            results[cid] = {"valid": ans == "y", "note": note, "omitted": p.get("omitted"), "sha": p["sha"],
                            "readme": os.path.relpath(rd, HERE), "runs": log,
                            "date": datetime.date.today().isoformat()}
            save_out(results)
            print(f"recorded {cid}: {'VALID (bug visible)' if ans == 'y' else 'NOT valid (bug not visible)'}")
        if not a.no_deploy:
            dp.stop(project)
    print("\nsummary:")
    for cid, r in sorted(load_out().items()):
        print(f"  {cid:28s} {r.get('valid')}  {r.get('note', '')}")


if __name__ == "__main__":
    main()
