import json
import tempfile
import unittest
from pathlib import Path
from loop_demo import run, verify, SOURCE, LIMITS, expected_decision

class LoopTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "state.json"

    def test_success(self):
        s = run(self.path)
        self.assertEqual((s["status"], s["round"], s["feedback"]), ("completed", 2, []))
        self.assertEqual(s["report"]["total"], 25)
        self.assertEqual(s["report"]["decision"], "approval_required")
        self.assertEqual(s["events"][0]["feedback"], ["total", "decision"])

    def test_stall(self):
        s = run(self.path, mode="blind")
        self.assertEqual((s["status"], s["round"]), ("stalled", 2))

    def test_budget(self):
        s = run(self.path, budget=1)
        self.assertEqual(s["status"], "budget_exhausted")

    def test_pause_and_resume(self):
        first = run(self.path, pause_after=1)
        self.assertEqual(first["status"], "paused")
        second = run(self.path, resume=True)
        self.assertEqual((second["status"], second["round"]), ("completed", 2))
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertEqual(len(second["events"]), 2)

    def test_failure(self):
        s = run(self.path, mode="error")
        self.assertEqual(s["status"], "failed")

    def test_duplicate_and_wrong_amounts(self):
        report = {"items": [{"id": "monitor", "amount": 0}, {"id": "monitor", "amount": 12}], "total": 25, "decision": "approval_required"}
        self.assertEqual(verify(report), ["items", "amounts"])

    def test_decision_independent_of_total(self):
        report = {"items": [{"id": k, "amount": v} for k, v in SOURCE.items()],
                  "total": 25, "decision": "no_additional_approval"}
        self.assertEqual(verify(report), ["decision"])

    def test_checkpoint_limits_mismatch(self):
        run(self.path, pause_after=1)
        state = json.loads(self.path.read_text())
        state["limits"]["approval_threshold"] = 30
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, "checkpoint incompatible"):
            run(self.path, resume=True)

    def test_checkpoint_policy_mismatch(self):
        run(self.path, pause_after=1)
        state = json.loads(self.path.read_text())
        state["policy"] = "different"
        self.path.write_text(json.dumps(state))
        with self.assertRaises(ValueError):
            run(self.path, resume=True)

    def test_source_unchanged(self):
        run(self.path)
        self.assertEqual(SOURCE, {"monitor": 12, "keyboard": 8, "dock": 5})

    def test_invalid_report_shape(self):
        for report in (None, [], {}, {"items": {}}, {"items": [None], "total": 0},
                       {"items": [{"id": 1, "amount": 100}], "total": 0}):
            with self.subTest(report=report):
                self.assertEqual(verify(report), ["format"])

    def test_invalid_report_total_type(self):
        report = {"items": [{"id": k, "amount": v} for k, v in SOURCE.items()], "total": "25", "decision": "approval_required"}
        self.assertEqual(verify(report), ["total"])

    def test_terminal_resume_denied(self):
        run(self.path)
        previous = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "checkpoint is terminal"):
            run(self.path, resume=True)
        self.assertEqual(self.path.read_bytes(), previous)

    def test_no_overwrite(self):
        run(self.path)
        previous = self.path.read_bytes()
        with self.assertRaises(FileExistsError):
            run(self.path)
        self.assertEqual(self.path.read_bytes(), previous)

    def test_checkpoint_invalid_round(self):
        run(self.path, pause_after=1)
        state = json.loads(self.path.read_text())
        state["round"] = -1
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, "checkpoint progress invalid"):
            run(self.path, resume=True)

    def test_checkpoint_event_mismatch(self):
        run(self.path, pause_after=1)
        state = json.loads(self.path.read_text())
        state["events"][0]["run_id"] = "other"
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, "checkpoint event mismatch"):
            run(self.path, resume=True)

    def test_checkpoint_evidence_mismatch(self):
        run(self.path, pause_after=1)
        state = json.loads(self.path.read_text())
        state["feedback"] = []
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, "checkpoint evidence mismatch"):
            run(self.path, resume=True)

    def test_invalid_limits(self):
        for kwargs in ({"budget": 0}, {"pause_after": 0}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    run(self.path, **kwargs)
                self.assertFalse(self.path.exists())

if __name__ == "__main__":
    unittest.main()
