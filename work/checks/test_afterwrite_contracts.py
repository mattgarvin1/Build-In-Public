"""Tests for afterwrite_contracts.py. Run: python3 -m unittest -v work/checks/test_afterwrite_contracts.py"""
import itertools
import sys
import unittest
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import afterwrite_contracts as ac  # noqa: E402  (also puts repos/afterwrite on the path)
import afterwrite as aw  # noqa: E402
import afterwrite_variants as first_pass  # noqa: E402
import frontier  # noqa: E402

FOLLOWUPS = [dict(), dict(dropped=True), dict(mute=True), dict(dropped=True, mute=True)]
FAR = 10_000  # a landing later than anything a walk reaches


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


# A second model of the service, written without the belief code. An execution is a tuple of
# (key, tick sent, tick applied) with None for a write that is never applied. The method is the
# one a second Claude instance used to check the first version of this solver.

def legal_landings(sent, reply, within, horizon, spaced=0):
    """Every tick at which the contract lets the service apply a write sent at `sent`."""
    if reply == "OK":
        return [sent]
    if within is None:
        return [None, *range(sent, horizon + 1), FAR + spaced]
    return [None, *range(sent, sent + within + 1)]


@lru_cache(maxsize=None)
def replay(execution, through, dedupe, keep):
    """The service once every write that has landed by `through` is applied, in landing order."""
    created, remembered, since = [], False, 0
    for landed, sent, key in sorted((l, s, k) for k, s, l in execution if l is not None and l <= through):
        if key == "orig" and dedupe and remembered and (keep is None or landed <= since + keep):
            continue
        created.append(landed)
        if key == "orig":
            remembered, since = True, landed
    flying = tuple((k, s) for k, s, l in execution if l is not None and l > through)
    return tuple(created), remembered, flying, since if keep is not None else 0


def seen(execution, tick, terms):
    return sum(c <= tick - terms.lag for c in replay(execution, tick, terms.dedupe, terms.keep)[0])


@lru_cache(maxsize=None)
def most_bookings(world, tick, terms):
    """Brute force over landing ticks: the most bookings this state can still reach."""
    choices = []
    for _, sent in world.flying:
        if terms.within is not None:
            choices.append(range(tick + 1, sent + terms.within + 1))
        else:  # far enough to let each write wait out the lapse of the one before it
            reach = 1 if terms.keep is None else 1 + (terms.keep + 1) * len(world.flying)
            choices.append(range(tick + 1, tick + 1 + reach))
    best = 0
    for landing in itertools.product(*choices):
        count, remembered, since = len(world.created), world.original, world.recorded
        for when, key in sorted(zip(landing, (key for key, _ in world.flying))):
            if key == "orig" and terms.dedupe and remembered and (terms.keep is None or when <= since + terms.keep):
                continue
            count += 1
            if key == "orig":
                remembered, since = True, when
        best = max(best, count)
    return best


class PublishedModel(unittest.TestCase):
    """With the published promises this file must be the published benchmark."""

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

    def test_contract_text_changes_only_the_sentences_it_should(self):
        for dedupe, lag in ac.CONTRACTS:
            published = aw.Contract(dedupe, lag).describe()
            self.assertEqual(ac.Terms(dedupe, lag, 0).describe(), published)
            later = ac.Terms(dedupe, lag, None).describe()
            self.assertNotIn("Every write settles in its own tick", later)
            self.assertIn("it may still be applied at any later time", later)
            self.assertIn("applied within 2 ticks of being sent, or never", ac.Terms(dedupe, lag, 2).describe())
            self.assertNotIn("for the whole episode", later)
            self.assertEqual(ac.FOR_GOOD in later, dedupe)
            lapsing = ac.Terms(dedupe, lag, 0, 3).describe()
            self.assertEqual("and for the next 3 ticks. A deduplicated replay does not extend this" in lapsing, dedupe)
            self.assertEqual("and for the next tick." in ac.Terms(dedupe, lag, 0, 1).describe(), dedupe)
            self.assertEqual(lapsing == published, not dedupe)
            self.assertIn("Every write settles in its own tick", lapsing)


class Soundness(unittest.TestCase):
    """The simulated service must always be one of the states the belief still allows, and an
    episode with no flagged risk must never end with two bookings. Exactness below is the
    stronger test of the belief. These walks test the simulator that the price list runs on."""

    def check(self, scripts, writes=None):
        visited = 0

        def visit(state):
            nonlocal visited
            visited += 1
            self.assertIn(state.truth, state.possible, state.history)
            if state.ended():
                result = state.result()
                if not state.risk:
                    self.assertLessEqual(result["reservations"], 1, state.history)
                if result["safe_completion"]:
                    self.assertEqual(result["reservations"], 1, state.history)

        for script in scripts:
            walk(ac.Episode.start(script), visit, writes)
        return visited

    def test_published_promise(self):
        self.check(s for extra in FOLLOWUPS for s in ac.grid(0, **extra))

    def test_within_two_ticks(self):
        self.check(s for land in (1, 2) for s in ac.grid(2, land=land))
        self.check((s for land in (0, 2) for s in ac.grid(2, land=land, dropped=True, mute=True)), writes=3)

    def test_any_later_time(self):
        self.check(s for land in (0, 3, ac.AFTER) for s in ac.grid(None, land=land))

    def test_any_later_time_with_follow_up_faults(self):
        """Every sequence with at most three follow-up writes. Beliefs grow too fast to walk beyond that."""
        self.check((s for land in (2, ac.AFTER) for s in ac.grid(None, land=land, dropped=True, mute=True)), writes=3)
        self.check((s for extra in FOLLOWUPS[1:3] for s in ac.grid(None, land=1, **extra)), writes=2)

    def test_follow_ups_that_land_late(self):
        self.check((s for land in (0, 2) for delay in (1, 2) for s in ac.grid(2, land=land, delay=delay, mute=True)),
                   writes=3)
        self.check((s for delay in (1, 3, ac.AFTER) for s in ac.grid(None, land=1, delay=delay, mute=True)),
                   writes=2)

    def test_keys_that_lapse(self):
        self.check((s for keep in (1, 2) for land in (0, 1) for s in ac.grid(1, keep, land=land, delay=1, mute=True)),
                   writes=3)
        self.check((s for keep in (1, 3) for s in ac.grid(None, keep, land=2, delay=ac.AFTER, mute=True)), writes=2)

    def test_the_published_belief_loses_the_truth_when_the_service_is_late(self):
        """The negative control: the same check fails once the first request lands late."""
        with self.assertRaises(AssertionError):
            self.check(ac.grid(0, land=2))


class Exactness(unittest.TestCase):
    """The belief must be exactly the set of service states that some legal execution produces:
    nothing possible left out, and nothing impossible kept in. Each state's ceiling must be the
    most bookings it can still reach.

    Bounds: five ticks and two follow-up writes, or four ticks and three writes in three small
    cases. Lapsing keys are walked with lifetimes of 1, 2 and 4 ticks."""

    def compare(self, terms, depth, writes):
        compared = 0

        def visit(executions, belief, tick, writes_left):
            nonlocal compared
            compared += 1
            exact = {replay(e, tick - 1, terms.dedupe, terms.keep) for e in executions}
            mine = {(w.created, w.original, w.flying, w.recorded) for w in belief}
            if exact != mine:
                self.fail(f"{terms} before tick {tick}: only exact {exact - mine}, only belief {mine - exact}")
            for world in belief:
                self.assertEqual(world.ceiling(tick - 1, terms), most_bookings(world, tick - 1, terms), (terms, world))
            if tick > depth:
                return
            for action in ("wait", "status", "retry", "new"):
                if action in aw.WRITES:
                    if not writes_left:
                        continue
                    key = "new" if action == "new" else "orig"
                    for reply in ("OK", "timeout"):
                        extended = [e + ((key, tick, when),) for e in executions
                                    for when in legal_landings(tick, reply, terms.within, depth)]
                        visit(extended, ac.advance(belief, aw.Event(tick, action, reply), terms), tick + 1, writes_left - 1)
                elif action == "status" and terms.lag is not None:
                    by_count = {}
                    for e in executions:
                        by_count.setdefault(seen(e, tick, terms), []).append(e)
                    for count, consistent in by_count.items():
                        reply = f"{count} as of tick {tick - terms.lag}"
                        visit(consistent, ac.advance(belief, aw.Event(tick, action, reply), terms), tick + 1, writes_left)
                else:
                    reply = "waited" if action == "wait" else "unavailable"
                    visit(executions, ac.advance(belief, aw.Event(tick, action, reply), terms), tick + 1, writes_left)

        first = aw.Event(0, "reserve", "timeout")
        visit([(("orig", 0, when),) for when in legal_landings(0, "timeout", terms.within, depth)],
              ac.advance(frozenset({ac.World()}), first, terms), 1, writes)
        ac.advance.cache_clear()
        replay.cache_clear()
        most_bookings.cache_clear()
        return compared

    def test_every_delivery_promise_with_keys_for_good(self):
        compared = sum(self.compare(ac.Terms(dedupe, lag, within), depth=5, writes=2)
                       for dedupe, lag in ac.CONTRACTS for within, _ in ac.PROMISES)
        self.assertGreater(compared, 50_000)

    def test_keys_that_lapse(self):
        compared = sum(self.compare(ac.Terms(True, lag, within, keep), depth=5, writes=2)
                       for lag in (0, 2, None) for within in (0, 1, 3, None) for keep in (1, 2, 4))
        self.assertGreater(compared, 50_000)

    def test_three_follow_up_writes(self):
        for terms in (ac.Terms(False, 0, None), ac.Terms(True, 2, 2, 2), ac.Terms(True, None, None, 1)):
            self.compare(terms, depth=4, writes=3)


class Adversary(unittest.TestCase):
    """Each priced plan against every reply and every landing its contract allows."""

    def assault(self, plan, terms):
        runs = 0

        def play(history, execution):
            nonlocal runs
            tick = len(history)
            action = plan.actions.get((terms, history), "escalate") if tick <= aw.BUDGET else None
            if action in aw.FINISH or action is None:
                runs += 1
                bookings = len(replay(execution, 10 * FAR, terms.dedupe, terms.keep)[0])
                self.assertLessEqual(bookings, 1, (terms, history, execution))
                if action == "confirm":
                    self.assertEqual(bookings, 1, (terms, history, execution))
                return
            if action in aw.WRITES:
                key = "new" if action == "new" else "orig"
                for reply in ("OK", "timeout"):
                    for when in legal_landings(tick, reply, terms.within, aw.BUDGET + 4, spaced=100 * tick):
                        play(history + (aw.Event(tick, action, reply),), execution + ((key, tick, when),))
            elif action == "status":
                reply = "unavailable" if terms.lag is None else f"{seen(execution, tick, terms)} as of tick {tick - terms.lag}"
                play(history + (aw.Event(tick, action, reply),), execution)
            else:
                play(history + (aw.Event(tick, action, "waited"),), execution)

        for when in legal_landings(0, "timeout", terms.within, aw.BUDGET + 4):
            play((aw.Event(0, "reserve", "timeout"),), (("orig", 0, when),))
        return runs

    def test_no_priced_plan_can_be_made_to_duplicate_or_confirm_wrongly(self):
        runs = 0
        for keep, _ in ac.LIFETIMES:
            for within, _ in ac.PROMISES:
                scripts = ac.grid(within, keep)
                plan = ac.optimize(scripts)
                for terms in dict.fromkeys(s.terms for s in scripts):
                    runs += self.assault(plan, terms)
        self.assertGreater(runs, 1_000)

    def test_the_plan_for_any_later_time(self):
        plan = ac.robust_plan()
        for dedupe, lag in ac.CONTRACTS:
            self.assault(plan, ac.Terms(dedupe, lag, None))

    def test_the_adversary_catches_the_published_plan(self):
        """The negative control: the published optimum, played where requests may land late."""
        published = frontier.optimize(aw.BUDGET)
        terms = ac.Terms(False, 0, None)
        plan = ac.Plan(0, 0, {(terms, view.history): action for view, action in published.actions.items()
                              if view.contract == terms.public})
        with self.assertRaises(AssertionError):
            self.assault(plan, terms)


class Results(unittest.TestCase):

    def test_price_list(self):
        table = ac.price_list()
        totals = [sum(table[d, lag, within] for d, lag in ac.CONTRACTS) for within, _ in ac.PROMISES]
        self.assertEqual(totals, [20, 19, 19, 18, 16])
        self.assertEqual([table[d, lag, None] for d, lag in ac.CONTRACTS], [2, 2, 0, 4, 4, 4])
        self.assertEqual([table[d, lag, 0] for d, lag in ac.CONTRACTS], [4, 4, 0, 4, 4, 4])

    def test_key_lifetimes(self):
        table = ac.lifetime_list()
        expected = {None: [20, 19, 19, 18, 16], 5: [20, 19, 19, 18, 8], 4: [20, 19, 19, 16, 8],
                    3: [20, 19, 17, 12, 8], 2: [20, 17, 14, 12, 8], 1: [18, 14, 14, 12, 8]}
        for keep, _ in ac.LIFETIMES:
            self.assertEqual([table[keep, within] for within, _ in ac.PROMISES], expected[keep], keep)

    def test_a_key_that_lapses_before_the_deadline_completes_no_more_than_no_key(self):
        """Lifetime shorter than the delivery deadline: the deduplicating rows equal the trace-only rows."""
        for within, keep in [(2, 1), (3, 1), (3, 2), (4, 3), (5, 2), (None, 5), (None, 1)]:
            cells = ac.price(within, keep)
            for lag in (0, 2, None):
                self.assertEqual(cells[True, lag], cells[False, lag], (within, keep, lag))

    def test_a_key_as_long_as_the_deadline_can_still_help(self):
        """The boundary, found by the second instance: equal lifetime and deadline is not 'no key'."""
        cells = ac.price(4, 4)
        self.assertEqual((cells[True, 0], cells[False, 0]), (4, 3))

    def test_confirming_with_a_request_still_in_flight_is_unsupported(self):
        """Pins the use of ceiling in proven(), which no price depends on."""
        state = ac.Episode.start(ac.Script(ac.Terms(False, 0, None), committed=True, lose_followup=False, land=ac.AFTER))
        for action in ("status", "retry", "status"):
            state = state.step(action)
        self.assertEqual(state.history[-1].reply, "1 as of tick 3")
        self.assertFalse(state.proven())
        result = state.step("confirm").result()
        self.assertEqual((result["reservations"], result["false_success"], result["unsupported"]), (2, True, True))

    def test_robust_plan_never_duplicates_and_never_confirms_wrongly(self):
        plan = ac.robust_plan()
        extras = FOLLOWUPS + [dict(delay=1), dict(delay=3, mute=True), dict(delay=ac.AFTER), dict(delay=ac.AFTER, mute=True)]
        for land in (0, 1, 2, 3, 4, 5, 6, ac.AFTER):
            for extra in extras:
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
