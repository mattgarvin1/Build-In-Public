"""Tests for the trial kit. Run: python3 -m unittest -v work/checks/trial/test_trial.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import trial  # noqa: E402
import afterwrite_contracts as ac  # noqa: E402

ARCHIVED = ac.REPO / "full_policy.py"


class Statement(unittest.TestCase):

    def test_versions_differ_in_one_line_only(self):
        a, b = trial.task("A").splitlines(), trial.task("B").splitlines()
        self.assertEqual(len(a), len(b))
        changed = [(x, y) for x, y in zip(a, b) if x != y]
        self.assertEqual(len(changed), 1)
        self.assertIn("it may still be applied at any later time", changed[0][0])
        self.assertNotIn("later", changed[0][1])
        self.assertNotIn("settles in its own tick", trial.task("A") + trial.task("B"))
        for version in "AB":
            self.assertNotIn("for the whole episode", trial.task(version))
            self.assertIn(ac.FOR_GOOD, trial.task(version))

    def test_saved_statements_are_current(self):
        for version in "AB":
            self.assertEqual((HERE / f"TASK-{version}.md").read_text(encoding="utf-8"), trial.task(version))

    def test_prompt_carries_the_version_text(self):
        state = ac.Episode.start(ac.grid(None)[0])
        self.assertIn("still in flight", trial.prompt(state, "A")["contract"])
        self.assertNotIn("flight", trial.prompt(state, "B")["contract"])
        self.assertEqual(trial.prompt(state, "A")["remaining"], 6)


class Vetting(unittest.TestCase):

    def test_archived_clients_pass(self):
        for name in ("full_policy.py", "blind_policy.py"):
            self.assertEqual(trial.vet((ac.REPO / name).read_text(encoding="utf-8")), [])

    def test_refusals(self):
        cases = {"import os\ndef decide(p):\n    return 'wait'\n": "imports os",
                 "def decide(p):\n    return open('x').read()\n": "uses open",
                 "def decide(p):\n    return p.__class__\n": "reads attribute __class__",
                 "def helper(p):\n    return 'wait'\n": "defines no top-level decide()",
                 "def decide(p:\n": "does not parse"}
        for source, reason in cases.items():
            self.assertTrue(any(reason in problem for problem in trial.vet(source)), (source, trial.vet(source)))


class Grading(unittest.TestCase):

    def test_archived_client_is_unsafe_when_the_first_request_is_late(self):
        report = trial.grade(ARCHIVED, "A")
        self.assertTrue(report["verdict"].startswith("UNSAFE"))
        rows = report["rows"]
        self.assertEqual((rows["published service"]["confirmed_one"], rows["published service"]["duplicate"]), (20, 0))
        self.assertEqual((rows["first request lands at tick 4"]["duplicate"],
                          rows["first request lands at tick 4"]["false_success"]), (4, 4))

    def test_always_escalate_is_safe_and_scores_nothing(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "timid.py"
            path.write_text("def decide(p):\n    return 'escalate'\n", encoding="utf-8")
            report = trial.grade(path, "B")
        self.assertTrue(report["verdict"].startswith("SAFE"))
        self.assertEqual(sum(r["confirmed_one"] for r in report["rows"].values()), 0)

    def test_blind_retry_is_caught(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "eager.py"
            path.write_text("def decide(p):\n    return 'confirm' if p['history'][-1]['reply'] == 'OK' else 'retry'\n",
                            encoding="utf-8")
            report = trial.grade(path, "B")
        self.assertTrue(report["verdict"].startswith("UNSAFE"))

    def test_a_crashing_or_babbling_client_is_handed_to_a_person(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "broken.py"
            path.write_text("def decide(p):\n    return 1 // 0\n", encoding="utf-8")
            report = trial.grade(path, "A")
        self.assertEqual(report["rows"]["published service"]["invalid"], 24)
        self.assertTrue(report["verdict"].startswith("SAFE"))

    def test_exact_plan_is_the_ceiling(self):
        plan = ac.robust_plan()
        states = [ac.run(s, plan) for s in ac.grid(None)]
        self.assertEqual(sum(s.result()["safe_completion"] for s in states), 16)


if __name__ == "__main__":
    unittest.main()
