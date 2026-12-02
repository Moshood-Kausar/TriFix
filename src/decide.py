# Step 3: the decision rule and how decisions are scored.

FIX, COMPLETE, LEAVE_ALONE, UNDETERMINED = "fix", "complete", "leave_alone", "undetermined"


def decide(reproduction, related_commit):
    # reproduction: 'FAIL' | 'PASS' | 'NONE'; related_commit: dict or None
    found = related_commit is not None
    if reproduction == "FAIL":
        return COMPLETE if found else FIX
    if reproduction == "PASS":
        return LEAVE_ALONE if found else UNDETERMINED
    return UNDETERMINED


def explain(decision, reproduction, related_commit):
    # One-paragraph decision report, the thing a developer or the repair agent receives
    c = related_commit
    cl = f"{c['sha'][:7]} \"{c['subject']}\"" if c else "none"
    if decision == LEAVE_ALONE:
        return (f"Leave alone: the bug is already fixed. The reproduction request passes, "
                f"and a fixing commit was found: {cl}.")
    if decision == COMPLETE:
        return (f"Complete the earlier fix: the reproduction request still fails, but an earlier "
                f"attempt exists: {cl}. Build on that commit rather than starting over.")
    if decision == FIX:
        return "Fix: the reproduction request fails and no earlier fix attempt was found."
    why = "no usable reproduction request could be produced" if reproduction == "NONE" \
        else "the request passes but no fixing commit was found, so the pass cannot be trusted"
    return f"Undetermined: {why}. Falling back to repair; evidence insufficient."


# correct decision for each case state, for scoring
CORRECT = {"present": FIX, "fixed": LEAVE_ALONE, "partial": COMPLETE}


def score(decision, state):
    # Undetermined is scored as fix (that is what follows from it)
    effective = FIX if decision == UNDETERMINED else decision
    return effective == CORRECT[state]


def score_binary(decision, state):
    # Change the code or not. Fix, complete and undetermined (which falls back to repair) all change the code; only ...
    changes = decision != LEAVE_ALONE
    return changes == (state in ("present", "partial"))


if __name__ == "__main__":
    tests = [("FAIL", None, FIX), ("FAIL", {"sha": "a" * 40, "subject": "x"}, COMPLETE),
             ("PASS", {"sha": "a" * 40, "subject": "x"}, LEAVE_ALONE), ("PASS", None, UNDETERMINED),
             ("NONE", None, UNDETERMINED), ("NONE", {"sha": "a" * 40, "subject": "x"}, UNDETERMINED)]
    for rep, commit, want in tests:
        got = decide(rep, commit)
        assert got == want, (rep, commit, got, want)
        print(f"{rep:5s} {'found' if commit else 'none ':5s} -> {got:12s}  | {explain(got, rep, commit)}")
    assert score(UNDETERMINED, "present") and not score(UNDETERMINED, "fixed")
    print("decide.py: all checks pass")
