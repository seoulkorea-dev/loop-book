import tempfile
import unittest
from unittest.mock import patch
import subprocess
from pathlib import Path
from pr_loop import init, run, approve, read, save, git, verify, validate_patch, INITIAL

class PRLoopTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "lab"
        init(self.root)

    def test_feedback_backpressure_and_resume(self):
        s = run(self.root)
        self.assertEqual(s["items"]["BUG-101"]["round"], 2)
        self.assertEqual(s["items"]["BUG-101"]["status"], "review")
        self.assertEqual(s["events"][1]["event"], "verification_failed")
        s = run(self.root)
        self.assertEqual(s["events"][-1]["event"], "backpressure")
        self.assertEqual(s["items"]["BUG-102"]["round"], 0)
        approve(self.root, "BUG-101")
        s = run(self.root)
        self.assertEqual(s["items"]["BUG-102"]["status"], "review")
        self.assertEqual(read(self.root / "repo" / "policy.json"), INITIAL)
        self.assertEqual(git(self.root / "repo", "status", "--porcelain"), "")

    def test_stop(self):
        (self.root / "STOP").touch()
        s = run(self.root)
        self.assertEqual(s["events"][-1]["event"], "operator_stop")
        self.assertEqual(s["items"]["BUG-101"]["round"], 0)

    def test_changed_candidate_rejected(self):
        run(self.root)
        save(self.root / "BUG-101" / "policy.json", INITIAL)
        with self.assertRaises(ValueError):
            approve(self.root, "BUG-101")

    def test_provider_failure_blocks_without_retries(self):
        with patch("pr_loop.candidate", side_effect=subprocess.CalledProcessError(1, ["codex"])):
            s = run(self.root, "codex")
        self.assertEqual(s["items"]["BUG-101"]["status"], "blocked")
        self.assertEqual(s["items"]["BUG-101"]["round"], 1)
        self.assertEqual(s["events"][-1]["event"], "provider_blocked")

    def test_scope_and_regression(self):
        self.assertFalse(validate_patch({"key":"discount_percent","value":10}, "shipping_free_at"))
        self.assertFalse(validate_patch({"key":"shipping_free_at","value":True}, "shipping_free_at"))
        self.assertIn("unrelated_policy_changed", verify(INITIAL,
                      {"shipping_free_at":50,"discount_percent":10}, "shipping_free_at", 50))

if __name__ == "__main__":
    unittest.main()
