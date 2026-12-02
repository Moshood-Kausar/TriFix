# Redo only the history step for TriFix rows already in the results.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import argparse, json, os, shutil, subprocess, time
import deploy as dp
from reproduce import rerun
from inspect_history import inspect, endpoints_from_script
from decide import decide, explain, score
from run import RESULTS, load_jsonl, log, evidence_text

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUP = os.path.join(HERE, "results", "archive", "results.before_rejudge.jsonl")
WORK = os.path.join(HERE, "work", "rejudge")


def _git(repo, *args):
    r = subprocess.run(["git", "-c", "safe.directory=*", *args], cwd=repo, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:300]}")
    return r.stdout


def row_sha(r):
    if r.get("deployed_sha"):
        return r["deployed_sha"]
    info = dp.bug_info(r["project"], r["issue"])
    return info["buggy"] if r["state"] == "present" else info["patched"][-1]


def checkout_for(r):
    # A repo checked out at the commit this row ran on; no deploy
    sha = row_sha(r)
    if r["state"] == "partial":
        repo = os.path.join(HERE, "partials", f"{r['project']}-{r['issue']}")
    else:
        repo = os.path.join(WORK, r["project"])
        mirror = dp.mirror_with(r["project"], sha)
        if not os.path.isdir(os.path.join(repo, ".git")):
            os.makedirs(WORK, exist_ok=True)
            subprocess.run(["git", "clone", "-q", mirror, repo], check=True)
        _git(repo, "fetch", "-q", "origin", "+refs/heads/*:refs/remotes/origin/*")
    _git(repo, "checkout", "-q", "-f", sha)
    return repo


def wait_for_runs():
    # This rewrites results.jsonl: wait until no run.py (any bug or --only run) is running
    pattern = r"run\.py ([a-z]|--only)"
    while subprocess.run(["pgrep", "-f", pattern], capture_output=True).returncode == 0:
        log("  waiting: a run.py is still running (results.jsonl must not change underneath) …")
        time.sleep(120)


def main():
    wait_for_runs()
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?"); ap.add_argument("issue", nargs="?", type=int)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--redo", action="store_true",
                    help="also rejudge rows already done with the current history step (history_version 2)")
    ap.add_argument("--allow-deploy", action="store_true",
                    help="redeploy for rows without saved evidence (otherwise they are skipped)")
    a = ap.parse_args()
    if not (a.project or a.all):
        ap.error("name a project (and optionally an issue), or pass --all")

    rows = load_jsonl(RESULTS)
    todo = [k for k, r in enumerate(rows) if r.get("condition") == "trifix" and r.get("reproduction") in ("FAIL", "PASS")
            and (a.redo or r.get("history_version") != 2)
            and (a.all or (r["project"] == a.project and (a.issue is None or r["issue"] == a.issue)))]
    if not todo:
        raise SystemExit("no matching FAIL/PASS trifix rows in results.jsonl")
    if not os.path.exists(BACKUP):
        shutil.copy(RESULTS, BACKUP)
        log(f"backup: {BACKUP}")

    changed, skipped = 0, []
    for k in todo:
        r = rows[k]
        script = open(r["script"]).read()
        ev = r.get("evidence")
        try:
            if ev:
                repo = checkout_for(r)
            elif a.allow_deploy:
                d = dp.deploy(r["project"], r["issue"], "buggy" if r["state"] == "present" else "patched")
                try:
                    outcome, detail = rerun(script, r.get("base_url") or d["url"], d.get("auth"), d.get("services"))
                finally:  # left running, it held port 8080 and blocked the next project's deploy
                    dp.stop(r["project"])
                ev = evidence_text({"script": script, "outcome": r["reproduction"], "detail": detail or ""})
                repo = d["repo"]
            else:
                skipped.append(r["case"])
                log(f"  {r['case']}: no saved evidence; skipped (use --allow-deploy)")
                continue
            ins = inspect(r["project"], r["issue"], repo, endpoints_from_script(script), False, ev, log=log)
        except (Exception, SystemExit) as e:  # e.g. a mirror that can't be fetched: keep going, report it
            skipped.append(r["case"])
            log(f"  {r['case']}: skipped after error: {str(e)[:300]}")
            continue
        rel = ins["related"]
        dec = decide(r["reproduction"], rel)
        old = (r.get("decision"), (r.get("related_sha") or "")[:7])
        rows[k] = dict(r, decision=dec, correct=score(dec, r["state"]),
                       related_sha=rel["sha"] if rel else None, related_subject=rel["subject"] if rel else None,
                       related_found_by=ins.get("related_found_by"),
                       inspect_why=ins.get("why"), files=ins.get("files"), file_types=ins.get("file_types"),
                       evidence=ev, report=explain(dec, r["reproduction"], rel),
                       rejudged=True, rejudged_ts=time.time(), history_version=2,
                       before_rejudge={"decision": old[0], "related_sha": r.get("related_sha")})
        new = (dec, (rel["sha"] if rel else "")[:7])
        changed += new != old
        log(f"  {r['case']} run{r['run']}: {old[0]} ({old[1] or 'none'}) -> {dec} ({new[1] or 'none'}) "
            f"{'ok' if score(dec, r['state']) else 'WRONG'}")
        with open(RESULTS, "w") as f:  # after every row, so an interruption loses nothing
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    log(f"done: {len(todo) - len(skipped)} row(s) rejudged, {changed} changed, {len(skipped)} skipped"
        f"{' ' + str(skipped) if skipped else ''}. Original rows: {BACKUP}")


if __name__ == "__main__":
    main()
