# Step 2: locate the related files and judge recent commits for an earlier fix.
import argparse, difflib, json, os, re, subprocess
from cases import report_text, spec_summary
from llm import complete, extract_json

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = 20            # commits to examine
MAX_FILES = 12         # files to follow in git log
# minimum slots per artifact type, so one type (e.g. many Java sources) cannot crowd out the
# test/config/data/container files behind the same endpoint; leftover slots go to the best scores
TYPE_QUOTA = {"source": 5, "test": 2, "config": 2, "data": 2, "container": 1}
DIFF_CHARS = 1500      # per-commit diff shown to the judge
EXCLUDE_DIRS = {".git", "node_modules", "target", "vendor", "build", "dist", ".venv", "venv", "__pycache__"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".pdf", ".zip", ".jar", ".war", ".lock", ".min.js", ".map"}

_TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "testing", "e2e", "it", "testdata"}
_CONFIG_EXT = (".yml", ".yaml", ".properties", ".ini", ".toml", ".conf", ".cfg", ".env", ".gradle", ".xml")
_DATA_EXT = (".json", ".csv", ".tsv", ".sql")
_DATA_DIRS = {"data", "fixtures", "fixture", "migrations", "migration", "seed", "seeds", "db"}
_DOC_EXT = (".md", ".rst", ".txt", ".adoc", ".po", ".pot")  # .po/.pot: translation catalogues


def artifact_type(path):
    # source | test | config | data | container | docs — by path and extension
    p = path.lower()
    parts = p.split("/")
    name = parts[-1]
    if (name.startswith(("dockerfile", "containerfile", "docker-compose", "compose."))
            or name.endswith(".dockerfile") or {"helm", "k8s", "kubernetes", "charts"} & set(parts[:-1])):
        return "container"
    if (_TEST_DIRS & set(parts[:-1]) or name.startswith("test_") or
            re.search(r"(_test|\.test|\.spec|tests?)\.[a-z]+$", name) or re.search(r"test(s|case)?\.java$", name)):
        return "test"
    if name.endswith(_DOC_EXT) or {"docs", "locale", "locales", "i18n"} & set(parts[:-1]):
        return "docs"
    if name.endswith(_DATA_EXT) or _DATA_DIRS & set(parts[:-1]):
        return "data"
    if name.endswith(_CONFIG_EXT) or name in ("settings.py", "config.py", "makefile") or {"config", "configs", "settings", "conf"} & set(parts[:-1]):
        return "config"
    return "source"


def _prompt(name):
    with open(os.path.join(HERE, "prompts", name)) as f:
        return f.read()


def _git(repo, *args):
    # errors="replace": some repos have non-UTF-8 files (old restcountries data is Latin-1), and the
    # term search now shows such commits; a strict decode raised and lost the whole history step
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def endpoints_from_script(script):
    # Paths the reproduction script requested, e.g
    if not script:
        return []
    paths = re.findall(r"""["'](/[A-Za-z0-9_\-./{}]+)["']""", script)
    return sorted(set(p for p in paths if len(p) > 1))[:6]


def locate(project, issue, repo, endpoints, strip_issue_number=False, log=None):
    # Return the repo files most related to the report (relative paths)
    rep = report_text(project, issue, strip_issue_number)
    user = (f"## Bug report\n{rep}\n\n## Endpoints used by the reproduction\n{', '.join(endpoints) or '(none)'}\n\n"
            f"## API specification (summary)\n{spec_summary(project, issue, 6000)}\n")
    try:
        terms = extract_json(complete(_prompt("locate.txt"), user)).get("terms", [])
    except Exception:
        terms = []
    # always add the path segments of the endpoints themselves
    for ep in endpoints:
        for seg in ep.strip("/").split("/"):
            if seg and not seg.startswith("{") and not re.fullmatch(r"v\d+|[A-Z]{2,3}|\d+", seg):
                terms.append(seg)
    terms = [t for t in dict.fromkeys(t.strip() for t in terms if t and len(t.strip()) > 2)][:10]
    if log:
        log(f"  locate terms: {terms}")

    scores = {}
    tracked = _git(repo, "ls-files").splitlines()
    for t in terms:
        out = _git(repo, "grep", "-I", "-i", "-l", "--", t)
        for f in out.splitlines():
            if any(part in EXCLUDE_DIRS for part in f.split("/")):
                continue
            if any(f.lower().endswith(e) for e in SKIP_EXT):
                continue
            # weight: specific terms first in the list count more
            scores[f] = scores.get(f, 0) + (len(terms) - terms.index(t))
    ranked = sorted(scores, key=lambda f: -scores[f])
    # every artifact type gets its quota first, then the best remaining files fill up to MAX_FILES
    files = []
    for kind, quota in TYPE_QUOTA.items():
        files += [f for f in ranked if artifact_type(f) == kind][:quota]
    # docs are never followed: they mention every endpoint and term but don't change behaviour
    files += [f for f in ranked if f not in files and artifact_type(f) != "docs"][:max(0, MAX_FILES - len(files))]
    files = sorted(files, key=lambda f: -scores[f])
    if log:
        log(f"  located files: " + ", ".join(f"{f} [{artifact_type(f)}]" for f in files))
    return files, terms


def files_by_type(files):
    out = {}
    for f in files:
        out.setdefault(artifact_type(f), []).append(f)
    return out


_ESC = re.compile(r"\\u([0-9a-fA-F]{4})")


def _decode(text):
    # Turn JSON-style \uXXXX escapes into characters so non-ASCII terms match
    return _ESC.sub(lambda m: chr(int(m.group(1), 16)), text)


NEAR = 150      # a change counts for a term if it lies within this many chars of it
SPAN = 600      # half-width of the text compared around each occurrence
ANCHOR = 60     # chars of surrounding text used to find the same spot on the other side
CTX = 40        # unchanged context shown on each side of a change
MAX_OCC = 40    # occurrences of a term examined per file


_JSON_WS = re.compile(r'\s*([:,\[\]{}])\s*')


def _compact_json(text):
    # Drop whitespace around JSON punctuation so pretty-printed and compact versions of the same data compare equal
    return _JSON_WS.sub(r"\1", text)


def _occurrences(text, term):
    out, low, t = [], text.lower(), term.lower()
    i = low.find(t)
    while i != -1 and len(out) < MAX_OCC:
        out.append(i)
        i = low.find(t, i + 1)
    return out


def _counterpart(src, dst, i, n):
    # Position in `dst` of the spot that sits at `src[i:i+n]`, found via the unchanged text just before (or else ...
    guess = i * len(dst) / max(len(src), 1)
    for anchor, shift in ((src[max(0, i - ANCHOR):i], lambda k, a: k + len(a)),
                          (src[i + n:i + n + ANCHOR], lambda k, a: k - n)):
        if len(anchor) < 20:
            continue
        hits, k = [], dst.find(anchor)
        while k != -1 and len(hits) < 200:
            hits.append(k)
            k = dst.find(anchor, k + 1)
        if hits:
            k = min(hits, key=lambda h: abs(h - guess))
            return max(0, shift(k, anchor))
    return None


def _inline_changes(a, b, ca, cb, n):
    # Word-diff-style rendering of the edits between windows a and b that lie within NEAR chars of the term (at ca ...
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
    near = [o for o in ops if (o[1] <= ca + n + NEAR and o[2] >= ca - NEAR) or
                              (o[3] <= cb + n + NEAR and o[4] >= cb - NEAR)]
    groups = []
    for o in near:
        if groups and o[1] - groups[-1][2] <= 8 and o[3] - groups[-1][4] <= 8:
            g = groups[-1]
            groups[-1] = ("replace", g[1], o[2], g[3], o[4])
        else:
            groups.append(o)
    out = []
    for _, i1, i2, j1, j2 in groups:
        old, new = a[i1:i2], b[j1:j2]
        if old.split() == new.split():
            continue  # whitespace-only edit
        mid = (f"{{-{old}-}}" if old else "") + (f"{{+{new}+}}" if new else "")
        out.append(f"…{a[max(0, i1 - CTX):i1]}{mid}{a[i2:i2 + CTX]}…")
    return out


def _term_changes(pre, post, term):
    # Edits a commit made near `term`, as inline word-diff snippets
    n, out, seen_post = len(term), [], set()
    for src, dst, forward in ((pre, post, True), (post, pre, False)):
        for i in _occurrences(src, term):
            if not forward and any(abs(i - p) < NEAR for p in seen_post):
                continue  # already covered from the pre side
            j = _counterpart(src, dst, i, n)
            a_text, b_text = (src, dst) if forward else (dst, src)
            ia, ib = (i, j) if forward else (j, i)
            if j is None:  # the whole neighbourhood is new or gone: show it as such
                w = src[max(0, i - CTX): i + n + CTX]
                out.append(f"…{{-{w}-}}…" if forward else f"…{{+{w}+}}…")
                continue
            if forward:
                seen_post.add(j)
            a0, b0 = max(0, ia - SPAN), max(0, ib - SPAN)
            out += _inline_changes(a_text[a0: ia + n + SPAN], b_text[b0: ib + n + SPAN], ia - a0, ib - b0, n)
    return list(dict.fromkeys(out))  # drop duplicates, keep order


def _focused_diff(repo, sha, files, terms):
    # For each located file this commit touched: what did it change near any of the report's ...
    touched = set(_git(repo, "show", "--name-only", "--format=", sha).split())
    hits = {t: 0 for t in terms}
    pieces = []
    for f in (files or []):
        if f not in touched:
            continue
        post = _decode(_git(repo, "show", f"{sha}:{f}"))
        pre = _decode(_git(repo, "show", f"{sha}^:{f}"))
        if f.lower().endswith(".json"):  # a reformat (pretty <-> compact) is not a change
            pre, post = _compact_json(pre), _compact_json(post)
        for t in terms:
            changes = _term_changes(pre, post, t)
            if changes:
                hits[t] += len(changes)
                for c in changes[:4]:
                    pieces.append(f"[{f}] near '{t}':\n  {c}")
    if not pieces:  # no term-specific change: show a little raw diff so the judge sees something real
        raw = _decode(_git(repo, "show", "--format=", "-U1", sha, *(["--", *files] if files else [])))
        lines = [l for l in raw.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        pieces = [l[:300] for l in lines[:10]]
    return "\n".join(pieces)[:DIFF_CHARS * 2], hits


TERM_RANGE = 500     # term search looks at the last N commits of the whole repo
TERM_COMMITS = 10    # at most this many commits found by term search are added
TERM_MAX_TERMS = 6   # the most specific locate terms are used for the search


def term_commits(repo, terms):
    # Commits anywhere in the repo (last TERM_RANGE commits) whose MESSAGE mentions a report term (git log --grep, ...
    terms = [t for t in terms if len(t) > 3 and "/" not in t][:TERM_MAX_TERMS]
    if not terms:
        return []
    last = _git(repo, "rev-list", f"--max-count={TERM_RANGE}", "HEAD").split()
    rng = [f"{last[-1]}..HEAD"] if len(last) == TERM_RANGE else ["HEAD"]
    found = {}
    for t in terms:
        hits = set(_git(repo, "log", *rng, "--format=%H", "-i", f"--grep={t}").split())
        hits |= set(_git(repo, "log", *rng, "--format=%H", f"-S{t}").split())
        for sha in hits:
            found.setdefault(sha, []).append(t)
    order = {s: i for i, s in enumerate(last)}  # newest first
    ranked = sorted(found.items(), key=lambda kv: (-len(kv[1]), order.get(kv[0], 1 << 30)))
    return ranked[:TERM_COMMITS]


def history(repo, files, terms=(), window=WINDOW):
    # Candidate commits: (1) the last `window` commits touching the located `files` (or the whole repo if none ...
    args = ["log", f"-n{window}", "--format=%H", ]
    if files:
        args += ["--", *files]
    by_file = _git(repo, *args).split()
    by_term = dict(term_commits(repo, list(terms)))
    commits = []
    for sha in dict.fromkeys(by_file + list(by_term)):
        date, subject, body = (_git(repo, "log", "-1", "--format=%ad%x1f%s%x1f%b", "--date=short", sha)
                               .split("\x1f") + ["", "", ""])[:3]
        changed = _git(repo, "show", "--name-only", "--format=", sha).split()
        if sha in by_file:
            shown, how = files, "touches files related to the reported endpoint"
        else:  # found by term search: show its own (non-doc) files
            shown = [f for f in changed if artifact_type(f) != "docs"][:MAX_FILES]
            how = f"its message or changes mention {', '.join(repr(t) for t in by_term[sha])}"
        diff, hits = _focused_diff(repo, sha, shown, list(terms))
        commits.append({"sha": sha, "date": date.strip(), "subject": subject.strip(), "body": body.strip(),
                        "files": changed, "diff": diff, "hits": hits, "found_by": how,
                        "ts": int(_git(repo, "log", "-1", "--format=%ct", sha).strip() or 0)})
    commits.sort(key=lambda c: -c["ts"])  # newest first, as the judge is told
    return commits


def judge(project, issue, commits, strip_issue_number=False, evidence="", files=()):
    if not commits:
        return None, "no commits in window"
    rep = report_text(project, issue, strip_issue_number)
    parts = []
    for i, c in enumerate(commits, 1):
        hits = ", ".join(f"{t}={n}" for t, n in c.get("hits", {}).items() if n) or "none"
        changed = ", ".join(f"{f} [{artifact_type(f)}]" for f in c["files"][:12])
        parts.append(f"### Commit {i}: {c['sha']}\ndate: {c['date']}\nmessage: {c['subject']}\n{c['body']}\n"
                     f"found because: {c.get('found_by', 'touches files related to the reported endpoint')}\n"
                     f"files: {changed}\nreport terms found in this commit's changes: {hits}\n"
                     f"```diff\n{c['diff']}\n```")
    ev = f"## What the reproduction request observed\n{evidence}\n\n" if evidence else ""
    located = "\n".join(f"- {kind}: {', '.join(fs)}" for kind, fs in files_by_type(files).items())
    loc = f"## Files related to the reported endpoint, by artifact type\n{located}\n\n" if located else ""
    user = f"## Bug report\n{rep}\n\n{ev}{loc}## Recent commits (newest first)\n" + "\n\n".join(parts)
    for attempt in range(3):  # a malformed JSON reply (seen once, podman-17524) is asked again
        try:
            ans = extract_json(complete(_prompt("inspect.txt"), user))
            break
        except (ValueError, AttributeError):
            if attempt == 2:
                raise
    sha = ans.get("related")
    if not sha or str(sha).strip().lower() in ("null", "none", "n/a", "-"):  # models sometimes quote null
        return None, ans.get("why", "")
    match = next((c for c in commits if c["sha"].startswith(str(sha))), None)
    if match is None:
        return None, f"model named unknown sha {sha}"
    match = dict(match, confidence=ans.get("confidence"), why=ans.get("why"))
    return match, ans.get("why", "")


def inspect(project, issue, repo, endpoints=(), strip_issue_number=False, evidence="", log=None):
    files, terms = locate(project, issue, repo, list(endpoints), strip_issue_number, log)
    commits = history(repo, files, terms)
    if log:
        log(f"  {len(commits)} commits in window; newest: " + (commits[0]['subject'] if commits else "-"))
    related, why = judge(project, issue, commits, strip_issue_number, evidence, files)
    if log:
        log(f"  related commit: {related['sha'][:7] + ' ' + related['subject'] if related else 'none'} — {why}")
    return {"related": related, "files": files, "file_types": {f: artifact_type(f) for f in files},
            "commits_seen": len(commits), "why": why,
            "related_found_by": related.get("found_by") if related else None,
            "candidates": [{"sha": c["sha"], "subject": c["subject"], "date": c["date"]} for c in commits]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("issue", type=int)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--endpoints", nargs="*", default=[])
    ap.add_argument("--strip-issue-number", action="store_true")
    ap.add_argument("--evidence", default="", help="what the reproduction observed, e.g. 'GET /v2/alpha/MA translations.fa == مراکش, expected المغرب'")
    a = ap.parse_args()
    r = inspect(a.project, a.issue, os.path.expanduser(a.repo), a.endpoints, a.strip_issue_number, a.evidence, log=print)
    print(json.dumps({k: v for k, v in r.items() if k != "candidates"}, indent=1, ensure_ascii=False, default=str)[:3000])
