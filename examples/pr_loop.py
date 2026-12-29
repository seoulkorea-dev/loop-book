"""Local PR-candidate exercise; never pushes, merges, or executes model text."""
import argparse
import json
import os
import subprocess
import time
from pathlib import Path

INITIAL = {"shipping_free_at": 100, "discount_percent": 5}
ISSUES = {
    "BUG-101": ("shipping_free_at", 50),
    "BUG-102": ("discount_percent", 10),
}
MAX_PENDING = 1
MAX_ROUNDS = 3
MAX_SECONDS = 120

def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True, timeout=20).stdout.strip()

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    os.replace(temp, path)

def init(root):
    root.mkdir(parents=True, exist_ok=False)
    repo = root / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Loop Lab")
    git(repo, "config", "user.email", "loop@example.invalid")
    save(repo / "policy.json", INITIAL)
    git(repo, "add", "policy.json")
    git(repo, "commit", "-qm", "Fixture baseline")
    state = {"version": 1, "base": git(repo, "rev-parse", "HEAD"),
             "items": {i: {"status": "queued", "round": 0, "feedback": []}
                       for i in ISSUES}, "events": []}
    save(root / "state.json", state)
    return state

def candidate(root, issue, old, feedback, mode, round_no, remaining):
    key, expected = ISSUES[issue]
    if mode == "fixture":
        return {"key": key, "value": old[key] if round_no == 1 else expected}
    prompt = (
        "Return ONLY a JSON object with key and integer value. "
        "Do not modify any files, call tools, or include prose. "
        f"Issue {issue}: set {key} to {expected}. "
        f"Current policy: {json.dumps(old)}. Previous verification: {feedback}. "
        "Do not change any other policy."
    )
    output = root / "agent-response.json"
    output.unlink(missing_ok=True)
    cmd = ["codex", "exec", "--sandbox", "read-only",
           "--output-last-message", str(output), prompt]
    subprocess.run(cmd, cwd=root / "repo", check=True, capture_output=True,
                   text=True, stdin=subprocess.DEVNULL, timeout=min(remaining, 90))
    return read(output)

def validate_patch(result, key):
    return (isinstance(result, dict) and set(result) == {"key", "value"}
            and result["key"] == key and type(result["value"]) is int
            and 0 <= result["value"] <= 100)

def verify(before, after, key, expected):
    """Deterministic independent check, not an agent's own success claim."""
    errors = []
    if set(before) != set(after) or any(
            type(v) is not int or v < 0 or v > 100 for v in after.values()):
        errors.append("invalid_policy")
    if after.get(key) != expected:
        errors.append(f"{key}: expected {expected}, got {after.get(key)}")
    if any(after.get(k) != v for k, v in before.items() if k != key):
        errors.append("unrelated_policy_changed")
    return errors

def run(root, mode="fixture"):
    state_path = root / "state.json"
    state = read(state_path)
    repo = root / "repo"
    start = time.monotonic()
    def record(issue, event, **details):
        state["events"].append({"issue": issue, "event": event, **details})
        save(state_path, state)
    if (root / "STOP").exists():
        record(None, "operator_stop")
        return state
    pending = sum(v["status"] == "review" for v in state["items"].values())
    if pending >= MAX_PENDING:
        record(None, "backpressure", pending=pending, limit=MAX_PENDING)
        return state
    issue = next((i for i, v in state["items"].items() if v["status"] == "queued"), None)
    if issue is None:
        return state
    item = state["items"][issue]
    worktree = root / issue
    if not worktree.exists():
        git(repo, "worktree", "add", "--detach", str(worktree), state["base"])
    key, expected = ISSUES[issue]
    baseline = json.loads(git(repo, "show", f"{state['base']}:policy.json"))
    while item["round"] < MAX_ROUNDS:
        if (root / "STOP").exists() or time.monotonic() - start >= MAX_SECONDS:
            record(issue, "paused")
            return state
        item["round"] += 1
        record(issue, "round_started", round=item["round"])
        try:
            remaining = MAX_SECONDS - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError("time limit")
            patch = candidate(root, issue, baseline, item["feedback"],
                              mode, item["round"], remaining)
            if not validate_patch(patch, key):
                raise ValueError("invalid candidate schema or scope")
        except (OSError, subprocess.SubprocessError) as exc:
            # Service/timeout failures require operator diagnosis, not blind retries.
            item["feedback"] = [type(exc).__name__]
            item["status"] = "blocked"
            record(issue, "provider_blocked", feedback=item["feedback"])
            return state
        except ValueError as exc:
            item["feedback"] = [type(exc).__name__]
            record(issue, "candidate_failed", feedback=item["feedback"])
            continue
        after = dict(baseline, **{key: patch["value"]})
        save(worktree / "policy.json", after)
        item["feedback"] = verify(baseline, read(worktree / "policy.json"), key, expected)
        diff = git(worktree, "diff", "--", "policy.json")
        if not item["feedback"]:
            item.update(status="review", diff=diff,
                        candidate=after, base=state["base"])
            record(issue, "review_requested", round=item["round"])
            return state
        record(issue, "verification_failed", feedback=item["feedback"])
    item["status"] = "blocked"
    record(issue, "round_limit")
    return state

def approve(root, issue):
    state = read(root / "state.json")
    item = state["items"][issue]
    if item["status"] != "review":
        raise ValueError("candidate is not awaiting review")
    repo, tree = root / "repo", root / issue
    baseline = json.loads(git(repo, "show", f"{item['base']}:policy.json"))
    key, expected = ISSUES[issue]
    if read(tree / "policy.json") != item["candidate"] or verify(
            baseline, read(tree / "policy.json"), key, expected):
        raise ValueError("candidate changed or failed verification")
    if git(tree, "diff", "--", "policy.json") != item["diff"]:
        raise ValueError("candidate diff changed")
    if git(tree, "status", "--porcelain") != "M policy.json":
        raise ValueError("unexpected worktree changes")
    item["status"] = "accepted"
    state["events"].append({"issue": issue, "event": "human_accepted"})
    save(root / "state.json", state)
    return state

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("action", choices=["init", "run", "approve", "status"])
    p.add_argument("--mode", choices=["fixture", "codex"], default="fixture")
    p.add_argument("--issue", choices=list(ISSUES))
    args = p.parse_args()
    root = args.root.resolve()
    if args.action == "init":
        state = init(root)
    elif args.action == "status":
        state = read(root / "state.json")
    else:
        # Serialise mutating calls; an interrupted process may leave the lock.
        lock = root / ".lock"
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            if args.action == "approve" and not args.issue:
                p.error("approve requires --issue")
            state = run(root, args.mode) if args.action == "run" else approve(root, args.issue)
        finally:
            os.close(fd)
            lock.unlink()
    print(json.dumps(state, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
