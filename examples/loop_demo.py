"""표준 라이브러리 기반의 결정적 모의 작성기와 반복 제어 실습."""
import argparse
import json
import os
import uuid
from pathlib import Path

SOURCE = {"monitor": 12, "keyboard": 8, "dock": 5}  # 만원 단위 가상 견적
LIMITS = {"budget": 30, "approval_threshold": 20}
POLICY = "purchase-review-v1"
SCHEMA = 2

def expected_decision():
    total = sum(SOURCE.values())
    if total > LIMITS["budget"]:
        return "budget_exceeded"
    if total >= LIMITS["approval_threshold"]:
        return "approval_required"
    return "no_additional_approval"

def verify(report):
    if not isinstance(report, dict) or not isinstance(report.get("items"), list):
        return ["format"]
    rows = report["items"]
    if any(not isinstance(row, dict) or type(row.get("id")) is not str
           or "amount" not in row for row in rows) or "total" not in report or "decision" not in report:
        return ["format"]
    ids = [row["id"] for row in rows]
    errors = []
    if sorted(ids) != sorted(SOURCE):
        errors.append("items")
    if any(type(row["amount"]) is not int or
           row["amount"] != SOURCE.get(row["id"]) for row in rows):
        errors.append("amounts")
    if type(report["total"]) is not int or report["total"] != sum(SOURCE.values()):
        errors.append("total")
    if report["decision"] != expected_decision():
        errors.append("decision")
    return errors

def write_report(previous, feedback, mode):
    # 실제 LLM 대신 오류와 수정을 재현하는 모의 작성기.
    if mode == "error":
        raise OSError("simulated write failure")
    if previous is None:
        return {"items": [{"id": k, "amount": v} for k, v in SOURCE.items()],
                "total": 24, "decision": "no_additional_approval"}
    report = json.loads(json.dumps(previous))
    if mode == "repair" and "total" in feedback:
        report["total"] = sum(SOURCE.values())
    if mode == "repair" and "decision" in feedback:
        report["decision"] = expected_decision()
    return report

def save(path, state):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)

def initial(mode, budget):
    return {"schema": SCHEMA, "policy": POLICY, "source": SOURCE.copy(), "limits": LIMITS.copy(),
            "run_id": uuid.uuid4().hex, "mode": mode, "budget": budget,
            "round": 0, "report": None, "feedback": [], "status": "running", "events": []}

def validate_checkpoint(state):
    # Check structure and consistency before using saved data.
    if not isinstance(state, dict):
        raise ValueError("checkpoint format invalid")
    required = {"schema", "policy", "source", "run_id", "mode", "budget", "limits",
                "round", "report", "feedback", "status", "events"}
    if not required.issubset(state):
        raise ValueError("checkpoint format invalid")
    if (state["schema"], state["policy"], state["source"], state["limits"]) != (SCHEMA, POLICY, SOURCE, LIMITS):
        raise ValueError("checkpoint incompatible")
    if state["status"] not in ("paused", "running"):
        raise ValueError("checkpoint is terminal")
    if (type(state["round"]) is not int or type(state["budget"]) is not int
            or not 0 <= state["round"] < state["budget"]
            or not isinstance(state["run_id"], str) or not state["run_id"]
            or not isinstance(state["events"], list)
            or len(state["events"]) != state["round"]
            or not isinstance(state["feedback"], list)):
        raise ValueError("checkpoint progress invalid")
    for i, event in enumerate(state["events"], 1):
        if (not isinstance(event, dict) or event.get("round") != i
                or event.get("run_id") != state["run_id"]
                or event.get("status") not in ("running", "paused")):
            raise ValueError("checkpoint event mismatch")
    if state["round"] == 0:
        if state["report"] is not None or state["feedback"] or state["status"] != "running":
            raise ValueError("checkpoint evidence mismatch")
    elif (state["report"] is None or verify(state["report"]) != state["feedback"]
          or not state["feedback"] or state["events"][-1].get("feedback") != state["feedback"]
          or state["events"][-1]["status"] != state["status"]):
        raise ValueError("checkpoint evidence mismatch")

def run(path, mode="repair", budget=3, resume=False, pause_after=None):
    if type(budget) is not int or budget < 1:
        raise ValueError("budget must be positive")
    if mode not in ("repair", "blind", "error"):
        raise ValueError("unknown mode")
    if pause_after is not None and (type(pause_after) is not int or pause_after < 1):
        raise ValueError("pause-after must be positive")
    if resume:
        state = json.loads(path.read_text(encoding="utf-8"))
        validate_checkpoint(state)
        if (mode, budget) != (state["mode"], state["budget"]):
            raise ValueError("mode and budget must match checkpoint")
        state["status"] = "running"
    else:
        if path.exists():
            raise FileExistsError("use a new checkpoint path or --resume")
        state = initial(mode, budget)
        save(path, state)
    while state["round"] < budget:
        previous = state["report"]
        prior_errors = state["feedback"]
        state["round"] += 1
        try:
            report = write_report(previous, prior_errors, mode)
            errors = verify(report)
            state.update(report=report, feedback=errors)
            if not errors:
                state["status"] = "completed"
            elif previous == report and prior_errors == errors:
                state["status"] = "stalled"
            elif state["round"] >= budget:
                state["status"] = "budget_exhausted"
            elif pause_after is not None and state["round"] >= pause_after:
                state["status"] = "paused"
            else:
                state["status"] = "running"
        except OSError as exc:
            state["status"] = "failed"
            state["error"] = str(exc)
        state["events"].append({"run_id": state["run_id"], "round": state["round"],
                                "status": state["status"], "feedback": state["feedback"][:]})
        save(path, state)
        if state["status"] != "running":
            break
    return state

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--mode", choices=["repair", "blind", "error"], default="repair")
    parser.add_argument("--budget", type=int, default=3)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--pause-after", type=int)
    args = parser.parse_args()
    try:
        state = run(args.checkpoint, args.mode, args.budget, args.resume, args.pause_after)
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({k: state[k] for k in ("status", "round", "feedback", "report")}, ensure_ascii=False))
    return 0 if state["status"] == "completed" else (2 if state["status"] == "paused" else 1)

if __name__ == "__main__":
    raise SystemExit(main())
