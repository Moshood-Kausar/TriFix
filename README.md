# TriFix

TriFix decides what an LLM repair tool should do with a bug report for a REST API service **before any code
is edited**: **fix** the bug, **leave** the code alone (it is already fixed), or **complete** an earlier,
incomplete fix. It reproduces the bug with HTTP requests against the running service, inspects the recent
commit history of the affected code, and applies a fixed rule.

## Setup

1. Install Docker, and clone Defects4REST into `./Defects4REST`, then `pip install -e Defects4REST`
   (or point `D4R_ROOT` at an existing checkout).
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and set `OPENAI_API_KEY` (and `GITHUB_TOKEN`, used to fetch issue reports).
   Optional: `TRIFIX_MODEL` (default `gpt-5.4-mini`) and `TRIFIX_EFFORT` (default `high`).

Run all commands from the repository root. Podman bugs build and start Podman as root, so `sudo` may ask
for a password.

## Usage

**Run one bug** (deploys its present and fixed versions and runs every condition on each):

```
python src/run.py restcountries 116
```

**Run only one state of a bug, or skip parts of the evaluation:**

```
python src/run.py dolibarr 33689 --only present     # only the present version
python src/run.py mastodon 29071 --skip-baseline    # TriFix and TriFix without history only
python src/run.py mastodon 29071 --skip-validity    # no re-run of the scripts on both versions
```

**Run the cases listed in `data/cases.json`** (for example the partly fixed versions):

```
python src/run.py --only partial                    # every case whose id contains "partial"
python src/run.py --only podman-15720-partial
python src/run.py --runs 3                          # every case, three runs each
```


## Output

For each version of the bug, TriFix prints one decision:

```
mastodon-29071-present  -> trifix: fix
mastodon-29071-fixed    -> trifix: leave_alone
dolibarr-29424-partial  -> trifix: complete
dolibarr-24661-present  -> trifix: undetermined
```

| Decision | Meaning |
|---|---|
| `fix` | the bug is present and was never addressed |
| `leave_alone` | the bug is already fixed; no change needed |
| `complete` | an earlier fix attempt exists but is incomplete; finish it |
| `undetermined` | not enough evidence; fall back to normal repair |

Decisions are saved to `results/results.jsonl`, and `python src/run.py --summary` prints the accuracy table.

## Layout

| path | contents |
|---|---|
| `src/` | the framework (`reproduce.py`, `inspect_history.py`, `decide.py`), the FixedBench baseline (`baseline.py`), deployment (`deploy.py`), model access (`llm.py`), case data (`cases.py`) and the experiment runner (`run.py`) |
| `prompts/` | all prompts, including the FixedBench abstain-or-fix prompt used verbatim |
| `tools/` | `validate_partials.py` (check partly fixed versions against the benchmark), `rejudge.py` (redo the history step) |
| `data/` | `selected_defects.csv` (the 41 evaluated bugs), `cases.json`, `partials.json` (partly fixed versions), `reports/` (cached issue reports), `scripts/` (generated reproduction scripts) |
| `results/` | `results.jsonl`, `validity.jsonl`, `partial_validation.json`, and `archive/` (excluded, incomplete and superseded rows) |
