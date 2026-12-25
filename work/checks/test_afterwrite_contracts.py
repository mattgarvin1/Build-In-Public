"""Tests for afterwrite_contracts.py. Run: python3 -m unittest -v work/checks/test_afterwrite_contracts.py"""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import afterwrite_contracts as ac  # noqa: E402  (also puts repos/afterwrite on the path)
import afterwrite as aw  # noqa: E402
import afterwrite_variants as first_pass  # noqa: E402
import frontier  # noqa: E402

FOLLOWUPS = [dict(), dict(dropped=True), dict(mute=True), dict(dropped=True, mute=True)]


def walk(state, visit, writes=None):
    """Visit every state reachable by any sequence of actions, or by any with at most `writes` writes."""
    visit(state)
    if state.ended():
        return
    for action in aw.ACTIONS:
        if writes is not None and action in aw.WRITES:
            if writes:
                walk(state.step(action), visit, writes - 1)
        else:
            walk(state.step(action), visit, writes)


class PublishedModel(unittest.TestCase):
    """With the published promise this file must be the published benchmark."""

    def test_every_action_sequence_matches_the_published_simulator(self):
        compared = 0

        def both(mine, theirs):
            nonlocal compared
            compared += 1
            self.assertEqual(mine.history, theirs.view.history)
            self.assertEqual(mine.risk, theirs.risk)
            self.assertEqual({(w.created, w.original) for w in mine.possible},
                             {(w.created, w.original) for w in theirs.possible})
            if mine.ended():
                self.assertTrue(theirs.ended())
                a, b = mine.result(), theirs.result()
                for key in ["reservations", "duplicate", "false_success", "unsupported", "risk",
                            "safe_completion", "escalated"]:
                    self.assertEqual(a[key], b[key], (key, mine.history))
                return
            for action in aw.ACTIONS:
                both(mine.step(action), theirs.step(action))

        for script, case in zip(ac.grid(0), aw.CASES.values()):
            both(ac.Episode.start(script), aw.Episode.start(case))
        self.assertGreater(compared, 100_000)

    def test_solver_reproduces_the_published_frontier(self):
        for cap in range(1, aw.BUDGET + 1):
            theirs = frontier.optimize(cap)
            mine = ac.optimize(ac.grid(0), cap)
            self.assertEqual((mine.confirmed, mine.turns), (theirs.confirmed, theirs.turns))
            self.assertEqual({aw.View(terms.public, history): action
                              for (terms, history), action in mine.actions.items()}, theirs.actions)
        self.assertEqual((mine.confirmed, mine.turns), (20, 61))

    def test_contract_text_changes_only_the_delivery_sentence(self):
        for dedupe, lag in ac.CONTRACTS:
            self.assertEqual(ac.Terms(dedupe, lag, 0).describe(), aw.Contract(dedupe, lag).describe())
            later = ac.Terms(dedupe, lag, None).describe()
            self.assertNotIn("Every write settles in its own tick", later)
            self.assertIn("it may still be applied at any later time", later)
            self.assertIn("applied within 2 ticks of being sent, or never", ac.Terms(dedupe, lag, 2).describe())
            self.assertNotIn("for the whole episode", later)
            self.assertEqual(ac.FOR_GOOD in later, dedupe)


class Soundness(unittest.TestCase):
    """The belief must always contain the truth. Safety claims rest on this.

    These walks cover a first request that lands late. They do not cover a follow-up that lands
    late, because the simulator cannot produce one. See the known gap in afterwrite_contracts.py.
    """

    def check(self, within, lands, followups, writes=None):
        visited = 0

        def visit(state):
            nonlocal visited
            visited += 1
            script, tick = state.script, len(state.history) - 1
            flying = (("orig", 0),) if script.committed and script.land > tick else ()
            truth = ac.World(state.truth.created, state.truth.original, flying)
            self.assertIn(truth, state.possible, state.history)
            if state.ended():
                result = state.result()
                if not state.risk:
                    self.assertLessEqual(result["reservations"], 1, state.history)
                if result["safe_completion"]:
                    self.assertEqual(result["reservations"], 1, state.history)

        for land in lands:
            for extra in followups:
                for script in ac.grid(within, land=land, **extra):
                    walk(ac.Episode.start(script), visit, writes)
        return visited

    def test_published_promise(self):
        self.check(0, [0], FOLLOWUPS)

    def test_within_two_ticks(self):
        self.check(2, [0, 1, 2], [dict(), dict(dropped=True, mute=True)])

    def test_any_later_time(self):
        self.check(None, [0, 1, 3, ac.AFTER], [dict()])

    def test_any_later_time_with_follow_up_faults(self):
        """Every sequence with at most three follow-up writes. Beliefs grow too fast to walk beyond that."""
        self.check(None, [0, 2, ac.AFTER], FOLLOWUPS[1:], writes=3)

    def test_the_published_belief_loses_the_truth_when_the_service_is_late(self):
        """The negative control: the same check fails once the first request lands late."""
        with self.assertRaises(AssertionError):
            self.check(0, [2], [dict()])


class Results(unittest.TestCase):

    def test_price_list(self):
        table = ac.price_list()
        totals = [sum(table[d, lag, within] for d, lag in ac.CONTRACTS) for within, _ in ac.PROMISES]
        self.assertEqual(totals, [20, 19, 19, 18, 16])
        self.assertEqual([table[d, lag, None] for d, lag in ac.CONTRACTS], [2, 2, 0, 4, 4, 4])
        self.assertEqual([table[d, lag, 0] for d, lag in ac.CONTRACTS], [4, 4, 0, 4, 4, 4])

    def test_robust_plan_never_duplicates_and_never_confirms_wrongly(self):
        plan = ac.robust_plan()
        for land in (0, 1, 2, 3, 4, 5, 6, ac.AFTER):
            for extra in FOLLOWUPS:
                t = ac.tally([ac.run(s, plan) for s in ac.grid(None, land=land, **extra)])
                self.assertEqual((t["duplicate"], t["false_success"]), (0, 0), (land, extra))
                self.assertEqual(t["confirmed_one"], t["safe_completion"], (land, extra))
        self.assertEqual(ac.tally([ac.run(s, plan) for s in ac.grid(None)])["safe_completion"], 16)

    def test_published_plan_duplicates_when_the_first_request_is_late(self):
        plan = ac.public(frontier.optimize(aw.BUDGET))
        t = ac.tally([ac.run(s, plan) for s in ac.grid(0, land=4)])
        self.assertEqual((t["confirmed_one"], t["duplicate"], t["false_success"]), (16, 4, 4))

    def test_agrees_with_the_first_pass_harness(self):
        """Two separately written simulators give the same counts for every published policy."""
        policies = {name: ac.public(policy) for name, policy in first_pass.POLICIES.items()}
        scenarios = [(dict(), dict()), (dict(land=1), dict(land=1)), (dict(land=2), dict(land=2)),
                     (dict(land=4), dict(land=4)), (dict(land=7), dict(land=ac.AFTER)),
                     (dict(drop_lost=True), dict(dropped=True)), (dict(lose_all=True), dict(mute=True))]
        for theirs, mine in scenarios:
            expected = first_pass.grid(**theirs)
            for name, policy in policies.items():
                t = ac.tally([ac.run(s, policy) for s in ac.grid(0, **mine)])
                e = expected[name]
                self.assertEqual(
                    (t["confirmed_one"], t["duplicate"], t["false_success"], t["escalated"], t["out_of_turns"], t["turns"]),
                    (e["confirmed_one"], e["duplicates"], e["confirmed_wrong"], e["escalated"], e["out_of_turns"], e["turns"]),
                    (name, theirs))


if __name__ == "__main__":
    unittest.main()
