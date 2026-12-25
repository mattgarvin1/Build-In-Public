"""Check the proposed policies on the weighted grid and beyond it."""
import unittest

import afterwrite as aw
import frontier as f


class FrontierTests(unittest.TestCase):
    def test_replay_every_budget(self):
        # Confirmations, optimal turns, capped-aware turns.
        rows = [(0, 24, 24), (8, 40, 44), (17, 56, 56),
                (19, 59, 59), (19, 59, 60), (20, 61, 61)]
        for cap, (count, turns, baseline) in enumerate(rows, 1):
            plan = f.optimize(cap)
            self.assertEqual((plan.confirmed, plan.turns), (count, turns))
            for policy, cost in [(plan, turns), (lambda v: f.capped_aware(v, cap), baseline)]:
                runs = [aw.run(c, policy) for c in aw.CASES.values()]
                self.assertTrue(all(len(s.view.history) - 1 <= cap for s in runs))
                result = aw.summary(runs)
                self.assertEqual(result["turns"], cost)
                self.assertEqual(result["safe_completion"], count)
                self.assertEqual(result["escalated"], 24 - count)
                self.assertFalse(result["risk"] or result["unsupported"])

    def test_every_contract_reply(self):
        # Drive the policy with a single concrete world at a time. Every write
        # can succeed, time out after success, or time out without taking effect.
        def visit(view, world):
            t = len(view.history)
            self.assertLessEqual(t, cap)
            self.assertLessEqual(len(world.created), 1)
            action = plan(view)
            if action == "confirm":
                self.assertEqual(len(world.created), 1)
                return
            if action == "escalate":
                return
            if action in {"retry", "new"}:
                accepted = world.accept(action, t, view.contract)
                replies = [("OK", accepted), ("timeout", accepted), ("timeout", world)]
            elif action == "status":
                replies = [(world.status(t, view.contract), world)]
            else:
                self.assertEqual(action, "wait")
                replies = [("waited", world)]
            for reply, actual in replies:
                event = aw.Event(t, action, reply)
                visit(aw.View(view.contract, view.history + (event,)), actual)

        for cap in range(1, aw.BUDGET + 1):
            plan = f.optimize(cap)
            for case in aw.CASES.values():
                start = aw.Episode.start(case)
                visit(start.view, start.truth)

    def test_no_clairvoyant_handoff(self):
        # The four trace-only, fresh-status starts are indistinguishable.
        # Even the two that will escalate must pay for the same first read.
        plan = f.optimize(2)
        runs = [aw.run(c, plan) for c in aw.CASES.values()
                if c.contract == aw.Contract(False, 0)]
        self.assertEqual({s.view.history[1].action for s in runs}, {"status"})
        self.assertEqual(aw.summary(runs)["turns"], 8)

    def test_budget_range(self):
        for cap in (0, aw.BUDGET + 1, 2.5, True):
            with self.assertRaises(ValueError):
                f.optimize(cap)


if __name__ == "__main__":
    unittest.main()
