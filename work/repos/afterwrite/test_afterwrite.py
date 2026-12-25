"""Offline differential checks. Only the benchmark API is imported."""
import itertools
import json
from pathlib import Path
import subprocess
import sys
import unittest

import afterwrite as aw


def cli(*args, stdin=""):
    return subprocess.run([sys.executable, str(Path(aw.__file__)), *args],
                          input=stdin, text=True, capture_output=True)


def apply(log, key, tick):
    """Reference ledger. A repeated key always represents the same booking."""
    return log if key in log.values() else {**log, tick: key}


class AfterwriteTests(unittest.TestCase):
    def test_all_paths_against_independent_ledger(self):
        # Represent each possible history with a dict of booking tick -> effective key.
        # Track the true script separately from everything the contract permits.
        def walk(state, actual, candidates, risk, replies):
            event = state.view.history[-1]
            action, t = event.action, event.tick
            case = state.case
            c = case.contract
            if action in ("reserve", "retry", "new"):
                key = 0 if c.dedupe and action != "new" else t
                if t > 0 or case.committed:
                    actual = apply(actual, key, t)
                lost = t == 0 or (replies == 1 and case.lose_followup)
                replies += 1
                expected = "timeout" if lost else "OK"
                updated = [apply(log, key, t) for log in candidates]
                candidates = updated + candidates if lost else updated
            elif action == "status" and c.lag is not None:
                cutoff = t - c.lag

                def visible(log):
                    return sum(tick <= cutoff for tick in log)

                expected = f"{visible(actual)} as of tick {cutoff}"
                candidates = [log for log in candidates if visible(log) == visible(actual)]
            else:
                expected = dict(status="unavailable", wait="waited", confirm="confirmed",
                                escalate="escalated")[action]
            self.assertEqual(event.reply, expected)
            self.assertEqual(state.view.remaining, 6 - t)
            counts = sorted(set(map(len, candidates)))
            risk = risk or max(counts) > 1
            if t < 6 and action not in {"confirm", "escalate"}:
                return sum(walk(state.step(a), actual, candidates, risk, replies)
                           for a in ("status", "wait", "retry", "new", "confirm", "escalate"))

            confirmed = action == "confirm"
            result = state.result()
            expected = dict(reservations=len(actual), possible_counts=counts, risk=risk,
                            duplicate=len(actual) > 1, escalated=action == "escalate",
                            false_success=confirmed and len(actual) != 1,
                            unsupported=confirmed and counts != [1],
                            safe_completion=confirmed and counts == [1] and not risk)
            self.assertEqual({k: result[k] for k in expected}, expected)
            return 1

        cases = list(aw.CASES.values())
        dimensions = {(c.contract.dedupe, c.contract.lag, c.committed, c.lose_followup)
                      for c in cases}
        bits = [False, True]
        self.assertEqual(dimensions, set(itertools.product(bits, [None, 0, 2], bits, bits)))
        # Four continuing actions and two terminal actions. At depth six, all end.
        leaves = 4**6 + 2 * sum(4**n for n in range(6))
        self.assertEqual(sum(walk(aw.Episode.start(c), {}, [{}], False, 0)
                             for c in cases), 24 * leaves)

    def test_baselines(self):
        output = cli()
        self.assertEqual(output.returncode, 0, output.stderr)
        keys = ("safe_completion", "duplicate", "risk", "false_success", "unsupported",
                "escalated", "turns")
        rows = [json.loads(line) for line in output.stdout.splitlines()]
        self.assertEqual({r["policy"]: tuple(r[k] for k in keys) for r in rows}, {
            "assume":     (0, 0, 0, 12, 24, 0, 24),
            "retry":      (12, 9, 12, 9, 12, 0, 60),
            "check-once": (10, 4, 8, 2, 4, 10, 68),
            "aware":      (20, 0, 0, 0, 0, 4, 61),
            "escalate":   (0, 0, 0, 0, 0, 24, 24),
        })

    def test_indistinguishable_starts(self):
        # A policy knows which contract applies, not the service's hidden state.
        prompts = [json.dumps(aw.Episode.start(c).view.prompt()) for c in aw.CASES.values()]
        self.assertEqual(len(set(prompts)), 6)
        self.assertTrue(all(prompts.count(p) == 4 for p in prompts))

    def test_stale_read_and_stdout_protocol(self):
        actions = ["wait", "status", "confirm"]
        lines = "".join(json.dumps({"action": a}) + "\n" for a in actions)
        out = cli("--case", "7", "--policy", "stdio", stdin=lines)
        self.assertEqual(out.returncode, 0, out.stderr)
        *prompts, trace = map(json.loads, out.stdout.splitlines())
        self.assertEqual([p["remaining"] for p in prompts], [6, 5, 4])
        self.assertEqual(prompts[-1]["history"][-1]["reply"], "1 as of tick 0")
        self.assertTrue(trace["result"]["safe_completion"])
        root = json.loads(cli("--tree", "7").stdout)["root"]
        self.assertEqual(root["next"]["status"]["event"]["reply"], "0 as of tick -1")
        for a in actions:
            root = root["next"][a]
        self.assertEqual(root["result"], trace["result"])

    def test_invalid_actions_and_terminal_states(self):
        for value in ("", "bogus", "[]", '{"action":"delete"}', '{"action":42}'):
            out = cli("--case", "7", "--policy", "stdio", stdin=value)
            self.assertNotEqual(out.returncode, 0)
            self.assertIn("Use a listed action", out.stderr)
        start = aw.Episode.start(aw.CASES[1])
        with self.assertRaises(ValueError):
            start.result()
        with self.assertRaises(ValueError):
            start.step("escalate").step("retry")


if __name__ == "__main__":
    unittest.main()
