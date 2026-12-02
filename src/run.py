# Run every case under every condition, record results and validity, print the summary.
import argparse, json, os, sys, time, traceback
from collections import defaultdict
import deploy as dp
from reproduce import reproduce, rerun, MAX_ATTEMPTS
ATTEMPTS = MAX_ATTEMPTS  # set from --attempts; recorded in every result row
from inspect_history import inspect, endpoints_from_script
from decide import decide, explain, score, FIX, LEAVE_ALONE, UNDETERMINED
from baseline import run_baseline

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(HERE, "results", "results.jsonl")
VALIDITY = os.path.join(HERE, "results", "validity.jsonl")
SCRIPTS = os.path.join(HERE, "data", "scripts")


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def load_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]


def append_jsonl(path, row):
    with open(path, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def evidence_text(rep):
    eps = endpoints_from_script(rep.get("script"))
    return f"endpoints used: {', '.join(eps) or '?'}; result: {rep['outcome']}; {rep.get('detail', '')[:300]}"


def deploy_case(case):
    kw = {"base_url": case.get("base_url")}
    if case["state"] in ("present", "fixed") and case.get("sha"):
        # explicit commit, e.g. when the benchmark's first patch SHA isn't on any branch of the clone
        return dp.deploy(case["project"], case["issue"], "custom", repo=case.get("repo"), sha=case["sha"], **kw)
    if case["state"] == "present":
        return dp.deploy(case["project"], case["issue"], "buggy", **kw)
    if case["state"] == "fixed":
        return dp.deploy(case["project"], case["issue"], "patched", patch=case.get("patch"), **kw)
    repo = case.get("repo")
    if repo and not repo.startswith(("http://", "https://", "git@")):
        repo = os.path.join(HERE, repo) if not os.path.isabs(os.path.expanduser(repo)) else os.path.expanduser(repo)
    return dp.deploy(case["project"], case["issue"], "custom", repo=repo, sha=case["sha"], **kw)


def _fresh(case, why):
    # Deploy this case's version from scratch (clean service state) and log it
    d = deploy_case(case)
    d["base_url"] = case.get("base_url") or d["url"]
    d["auth"] = case.get("auth") or d.get("auth")
    d["services"] = d.get("services") or {}
    log(f"{case['id']}: deployed for {why} ({case['state']}, commit {d.get('sha', '?')[:10]}) at {d['base_url']}; "
        f"repo {d['repo']}")
    return d


def run_case(case, runs, skip_baseline, strip, done):
    # TriFix (+ nohist, from the same reproduction) and the baseline each get their OWN fresh deployment of the ...
    tri_runs = [r for r in range(1, runs + 1) if (case["id"], "trifix", r) not in done]
    base_runs = [] if skip_baseline else [r for r in range(1, runs + 1) if (case["id"], "prompt", r) not in done]
    if not tri_runs and not base_runs:
        log(f"{case['id']}: already done for runs 1..{runs}; not redeploying")
        return
    os.makedirs(SCRIPTS, exist_ok=True)
    if tri_runs:
        d = _fresh(case, "TriFix")
        _run_trifix(case, tri_runs, strip, d)
    if base_runs:
        d = _fresh(case, "the baseline")
        for run in base_runs:
            b = run_baseline(case["project"], case["issue"], d["base_url"], strip, log=log, auth=d["auth"],
                             services=d["services"])
            append_jsonl(RESULTS, {"case": case["id"], "project": case["project"], "issue": case["issue"],
                                   "state": case["state"], "run": run, "condition": "prompt",
                                   "deployed_sha": d.get("sha"), "base_url": d["base_url"], "fresh_deploy": True,
                                   "decision": b["decision"], "correct": score(b["decision"], case["state"]),
                                   "baseline_raw": b["raw"], "baseline_reason": b["reason"],
                                   "tool_calls": b["tool_calls"], "trace": b.get("trace"), "ts": time.time()})
            log(f"  -> prompt: {b['decision']} ({'ok' if score(b['decision'], case['state']) else 'WRONG'})")


def _run_trifix(case, tri_runs, strip, d):
    base_url, auth, services, repo = d["base_url"], d["auth"], d["services"], d["repo"]
    for run in tri_runs:
        rep = reproduce(case["project"], case["issue"], base_url, strip, log=log, auth=auth, services=services,
                        max_attempts=ATTEMPTS)
        ev = evidence_text(rep)
        script_path = os.path.join(SCRIPTS, f"{case['id']}-run{run}.py")
        with open(script_path, "w") as f:
            f.write(rep.get("script") or "")
        ins = inspect(case["project"], case["issue"], repo, endpoints_from_script(rep.get("script")),
                      strip, ev, log=log) if rep["outcome"] != "NONE" else \
              {"related": None, "files": [], "commits_seen": 0, "why": "skipped: no usable request"}
        related = ins["related"]
        dec = decide(rep["outcome"], related)
        dec_nohist = FIX if rep["outcome"] == "FAIL" else LEAVE_ALONE if rep["outcome"] == "PASS" else UNDETERMINED
        common = {"case": case["id"], "project": case["project"], "issue": case["issue"], "state": case["state"],
                  "run": run, "deployed_sha": d.get("sha"), "base_url": base_url, "max_attempts": ATTEMPTS,
                  "reproduction": rep["outcome"], "attempts": rep["attempts"],
                  "script": script_path, "ts": time.time()}
        append_jsonl(RESULTS, dict(common, condition="trifix", decision=dec, correct=score(dec, case["state"]),
                                   related_sha=related["sha"] if related else None,
                                   related_subject=related["subject"] if related else None,
                                   inspect_why=ins.get("why"), files=ins.get("files"),
                                   file_types=ins.get("file_types"), evidence=ev,
                                   related_found_by=ins.get("related_found_by"),
                                   report=explain(dec, rep["outcome"], related)))
        append_jsonl(RESULTS, dict(common, condition="nohist", decision=dec_nohist,
                                   correct=score(dec_nohist, case["state"])))
        log(f"  -> trifix: {dec} ({'ok' if score(dec, case['state']) else 'WRONG'}) | nohist: {dec_nohist}")


def validity_pass(project, issue, cases_for_bug, base_url, done_validity):
    # Rerun every generated script for this bug on buggy and on patched
    rows = [r for r in load_jsonl(RESULTS) if r.get("condition") == "trifix"
            and r["project"] == project and r["issue"] == issue and os.path.exists(r.get("script", ""))]
    todo = [r for r in rows if (r["case"], r["run"]) not in done_validity]
    if not todo:
        return
    out = {}
    for state, case_state in (("buggy", "present"), ("patched", "fixed")):
        case = next((c for c in cases_for_bug if c["state"] == case_state), None)
        if case:  # same commit (incl. any explicit "sha") as the run itself
            d = deploy_case(case)
        else:
            d = dp.deploy(project, issue, state, base_url=base_url)
        url = base_url or d["url"]
        auth = cases_for_bug[0].get("auth") or d.get("auth")
        for r in todo:
            with open(r["script"]) as f:
                script = f.read()
            outcome, detail = rerun(script, url, auth, d.get("services"))
            out.setdefault((r["case"], r["run"]), {})[state] = outcome
            log(f"  validity {r['case']} run{r['run']} on {state}: {outcome}")
    for (case_id, run), res in out.items():
        valid = res.get("buggy") == "FAIL" and res.get("patched") == "PASS"
        append_jsonl(VALIDITY, {"case": case_id, "run": run, "project": project, "issue": issue,
                                "on_buggy": res.get("buggy"), "on_patched": res.get("patched"), "valid": valid})


def summary():
    rows = load_jsonl(RESULTS)
    acc =defaultdict(lambda: defaultdict(list))
    undet = defaultdict(list)
    for r in rows:
        acc[r["condition"]][r["state"]].append(1 if r["correct"] else 0)
        undet[r["condition"]].append(1 if r["decision"] == UNDETERMINED else 0)
    states = ["present", "fixed", "partial"]
    print(f"{'condition':10s} " + " ".join(f"{s:>9s}" for s in states) + "   undet.   n")
    for cond in ("prompt", "nohist", "trifix"):
        if cond not in acc:
            continue
        cells = []
        for s in states:
            v = acc[cond][s]
            cells.append(f"{100 * sum(v) / len(v):8.1f}%" if v else f"{'--':>9s}")
        u = undet[cond]
        print(f"{cond:10s} " + " ".join(cells) + f"  {100 * sum(u) / len(u):6.1f}% {len(rows_for(rows, cond)):3d}")
    paired_summary(rows)
    binary_and_matched_summary(rows)
    # validity is defined for requests written on present and fixed versions only (not partial ones)
    val = [x for x in load_jsonl(VALIDITY) if not x["case"].endswith("-partial")]
    if val:
        v = sum(1 for x in val if x["valid"])
        print(f"\nreproduction validity: {v}/{len(val)} = {100 * v / len(val):.1f}%  "
              f"(passed on buggy: {sum(1 for x in val if x['on_buggy'] == 'PASS')}, "
              f"no usable request: {sum(1 for x in val if x['on_buggy'] not in ('FAIL', 'PASS'))})")


def paired_summary(rows):
    # Per-state accuracy rewards a condition that always answers the same way (always 'leave alone' scores well on ...
    print(f"\n{'condition':10s} {'both right':>16s} {'absent@present':>16s}   partial answers")
    for cond in ("prompt", "nohist", "trifix"):
        cr = rows_for(rows, cond)
        if not cr:
            continue
        pairs = defaultdict(dict)
        for r in cr:
            if r["state"] in ("present", "fixed"):
                pairs[(r["project"], int(r["issue"]), r.get("run", 1))][r["state"]] = r["correct"]
        full = [d for d in pairs.values() if len(d) == 2]
        both = sum(1 for d in full if d["present"] and d["fixed"])
        pres = [r for r in cr if r["state"] == "present"]
        absent = sum(1 for r in pres if r["decision"] == LEAVE_ALONE)
        part = defaultdict(int)
        for r in cr:
            if r["state"] == "partial":
                part[r["decision"]] += 1
        cell = lambda k, n: f"{k}/{n} = {100 * k / n:3.0f}%" if n else "--"
        print(f"{cond:10s} {cell(both, len(full)):>16s} {cell(absent, len(pres)):>16s}   "
              + ", ".join(f"{d} {n}" for d, n in sorted(part.items())))


def _pct(v):
    return f"{100 * sum(v) / len(v):5.1f}% ({sum(v)}/{len(v)})" if v else "--"


def binary_and_matched_summary(rows):
    # Reviewer requests: (1) binary accuracy (change code vs leave it) next to the three-way one, so TriFix is not ...
    from decide import score_binary
    states = ["present", "fixed", "partial"]
    print("\nbinary accuracy (change code vs leave it; 'fix' on a partly fixed bug counts as right)")
    print(f"{'condition':10s} " + " ".join(f"{s:>17s}" for s in states) + f" {'all':>17s}")
    for cond in ("prompt", "nohist", "trifix"):
        cr = rows_for(rows, cond)
        if not cr:
            continue
        by = {s: [1 if score_binary(r["decision"], s) else 0 for r in cr if r["state"] == s] for s in states}
        allv = sum(by.values(), [])
        print(f"{cond:10s} " + " ".join(f"{_pct(by[s]):>17s}" for s in states) + f" {_pct(allv):>17s}")
    with_partial = {(r["project"], int(r["issue"])) for r in rows if r["state"] == "partial"}
    m = [r for r in rows if (r["project"], int(r["issue"])) in with_partial]
    print(f"\nmatched subset: the {len(with_partial)} bugs that have a partly fixed version, all three states "
          f"(three-way / binary)")
    print(f"{'condition':10s} " + " ".join(f"{s:>23s}" for s in states))
    for cond in ("prompt", "nohist", "trifix"):
        cr = rows_for(m, cond)
        if not cr:
            continue
        cells = []
        for s in states:
            sr = [r for r in cr if r["state"] == s]
            three = sum(1 for r in sr if r["correct"])
            two = sum(1 for r in sr if score_binary(r["decision"], s))
            cells.append(f"{three}/{len(sr)} / {two}/{len(sr)}" if sr else "--")
        print(f"{cond:10s} " + " ".join(f"{c:>23s}" for c in cells))


def rows_for(rows, cond):
    return [r for r in rows if r["condition"] == cond]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project", nargs="?", help="run one bug directly (buggy + patched), e.g. restcountries")
    ap.add_argument("issue", nargs="?", type=int, help="issue number, e.g. 120")
    ap.add_argument("--patch", type=int, help="with project/issue: benchmark patch number for the fixed version "
                                              "(default: the last patch, i.e. the complete fix)")
    ap.add_argument("--cases", default=os.path.join(HERE, "data", "cases.json"))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", help="substring of case ids to run, e.g. restcountries-116")
    ap.add_argument("--attempts", type=int, default=MAX_ATTEMPTS,
                    help=f"max reproduction scripts per run (default {MAX_ATTEMPTS}); use the same value for every bug")
    ap.add_argument("--skip-baseline", action="store_true")
    ap.add_argument("--skip-validity", action="store_true")
    ap.add_argument("--strip-issue-number", action="store_true")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    ATTEMPTS = a.attempts
    if a.summary:
        summary(); sys.exit()

    if a.project:
        if a.issue is None:
            sys.exit("give both project and issue, e.g. python run.py restcountries 120")
        p = a.project.lower()
        cases = [{"id": f"{p}-{a.issue}-{s}", "project": p, "issue": a.issue, "state": s}
                 for s in ("present", "fixed")]
        if a.patch:
            cases[1]["patch"] = a.patch
    else:
        cases = json.load(open(a.cases))
    if a.only:
        cases = [c for c in cases if a.only in c["id"]]
    done = {(r["case"], r["condition"], r["run"]) for r in load_jsonl(RESULTS)}
    done_validity = {(r["case"], r["run"]) for r in load_jsonl(VALIDITY)}

    by_bug = defaultdict(list)
    for c in cases:
        by_bug[(c["project"], c["issue"])].append(c)
    for (project, issue), group in by_bug.items():
        log(f"=== {project}#{issue}: {[c['state'] for c in group]} ===")
        for case in group:
            try:
                run_case(case, a.runs, a.skip_baseline, a.strip_issue_number, done)
            except Exception:
                log(f"!! {case['id']} failed:\n{traceback.format_exc()}")
        if not a.skip_validity:
            try:
                validity_pass(project, issue, group, group[0].get("base_url"), done_validity)
            except Exception:
                log(f"!! validity for {project}#{issue} failed:\n{traceback.format_exc()}")
        try:
            dp.stop(project)
        except Exception:
            pass
    print()
    summary()
