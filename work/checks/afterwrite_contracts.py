"""Reviewer build: what each promise in a write contract is worth. Offline.

Usage: python3 work/checks/afterwrite_contracts.py

Added by Claude after the first-pass review, 24 December 2026. It edits no
prototype and build.py never packages this folder. Set AFTERWRITE_REPO to
point at another copy of repos/afterwrite.

Afterwrite's published contract says "Every write settles in its own tick".
This file replaces that sentence with weaker promises and computes, exactly,
how many of the 24 published cases a client can still finish safely:

  within = 0     the published promise: a write settles in its own tick
  within = n     a timed-out write is applied within n ticks, or never
  within = None  a timed-out write may be applied at any later time

The belief update below is the published one plus writes in flight. With
within = 0 it is identical to afterwrite.advance, and the solver reproduces
frontier.py case for case. test_afterwrite_contracts.py checks both.

One assumption carries the last column. A deduplicating key is taken to hold
for good, also against a request that lands after the episode has ended. The
published sentence says "for the whole episode", which settles nothing about
later arrivals. If the key lapses while a request can still land, the dedupe
rows under "any later time" fall from 4, 4, 4 to 2, 2, 0 and the total from 16
to 8. A second Claude instance computed the 8 with a separately written
enumerator. This file does not model a key that expires.

Known gap: the simulator here applies a timed-out follow-up at once or never.
Only the first request can land late. The belief update does allow late
follow-ups, and the same second instance compared it with the exact set of
legal executions (486,172 states, no mismatch), but no test in this folder
does that yet.
"""
from __future__ import annotations

import itertools
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(os.environ.get("AFTERWRITE_REPO",
                           Path(__file__).resolve().parent.parent / "repos" / "afterwrite"))
sys.path.insert(0, str(REPO))
import afterwrite as aw  # noqa: E402
import frontier  # noqa: E402

BUDGET = aw.BUDGET
AFTER = 99  # a landing tick later than any episode: the write arrives after the agent has stopped
SETTLES = "Every write settles in its own tick. A timeout can mean accepted or dropped."
KEY = "The same key can create at most one reservation for the whole episode."
# Keeps the published opening words, which the two archived clients search for.
FOR_GOOD = "The same key can create at most one reservation, ever."


@dataclass(frozen=True)
class Terms:
    """The public contract: the published two promises plus one about delivery."""
    dedupe: bool
    lag: int | None
    within: int | None = 0

    @property
    def public(self) -> aw.Contract:
        return aw.Contract(self.dedupe, self.lag)

    def describe(self) -> str:
        text = self.public.describe()
        if self.within == 0:
            return text
        late = ("it may still be applied at any later time." if self.within is None else
                f"it is applied within {self.within} tick{'s' * (self.within != 1)} of being sent, or never.")
        assert SETTLES in text
        text = text.replace(SETTLES, "A write that returns OK settled in its own tick. A timeout can mean "
                                     "accepted, dropped or still in flight: " + late)
        # A request can now land after the episode, so "for the whole episode" no longer says enough.
        return text.replace(KEY, FOR_GOOD)


@dataclass(frozen=True)
class World:
    """One state of the service that the client cannot rule out."""
    created: tuple[int, ...] = ()            # ticks at which bookings were created
    original: bool = False                   # a booking under the original key exists
    flying: tuple[tuple[str, int], ...] = ()  # (key, tick sent) of writes still in flight

    def apply(self, key: str, tick: int, terms: Terms) -> World:
        if key == "orig" and self.original and terms.dedupe:
            return self
        return World(self.created + (tick,), self.original or key == "orig", self.flying)

    def ceiling(self, terms: Terms) -> int:
        """The most bookings this world can reach if everything in flight lands."""
        world = self
        for key, _ in self.flying:
            world = world.apply(key, 0, terms)
        return len(world.created)

    def status(self, tick: int, terms: Terms) -> str:
        if terms.lag is None:
            return "unavailable"
        cutoff = tick - terms.lag
        return f"{sum(t <= cutoff for t in self.created)} as of tick {cutoff}"


def drift(world: World, tick: int, terms: Terms) -> set[World]:
    """Each write in flight either lands at this tick or stays in flight, if it still may."""
    states = {World(world.created, world.original)}
    for key, sent in world.flying:
        moved = set()
        for w in states:
            moved.add(w.apply(key, tick, terms))
            if terms.within is None or tick < sent + terms.within:
                moved.add(World(w.created, w.original, w.flying + ((key, sent),)))
        states = moved
    return states


@lru_cache(maxsize=None)
def advance(possible: frozenset[World], event: aw.Event, terms: Terms) -> frozenset[World]:
    """Update belief from the public contract alone. Never consult the fault script."""
    possible = frozenset(w for old in possible for w in drift(old, event.tick, terms))
    if event.action in aw.WRITES:
        key = "new" if event.action == "new" else "orig"
        accepted = frozenset(w.apply(key, event.tick, terms) for w in possible)
        if event.reply != "timeout":
            return accepted
        flying = frozenset() if terms.within == 0 else frozenset(
            World(w.created, w.original, w.flying + ((key, event.tick),)) for w in possible)
        return accepted | possible | flying
    if event.action == "status":
        return frozenset(w for w in possible if w.status(event.tick, terms) == event.reply)
    return possible


@dataclass(frozen=True)
class Script:
    """The hidden truth of one case. The first four fields are the published grid."""
    terms: Terms
    committed: bool
    lose_followup: bool
    land: int = 0          # tick at which a committed first request is applied; 0 is the published service
    dropped: bool = False  # a follow-up whose reply is lost never reaches the service
    mute: bool = False     # in a lost-reply case every follow-up reply is lost, not only the first


@dataclass(frozen=True)
class Episode:
    script: Script
    truth: World
    possible: frozenset[World]
    history: tuple[aw.Event, ...]
    risk: bool = False

    @property
    def terms(self) -> Terms:
        return self.script.terms

    @property
    def view(self) -> tuple[Terms, tuple[aw.Event, ...]]:
        return self.terms, self.history

    @property
    def public_view(self) -> aw.View:
        return aw.View(self.terms.public, self.history)

    @property
    def remaining(self) -> int:
        return BUDGET + 1 - len(self.history)

    @classmethod
    def start(cls, script: Script) -> Episode:
        first = aw.Event(0, "reserve", "timeout")
        truth = World()
        if script.committed and script.land == 0:
            truth = truth.apply("orig", 0, script.terms)
        return cls(script, truth, advance(frozenset({World()}), first, script.terms), (first,))

    def ended(self) -> bool:
        return self.history[-1].action in aw.FINISH or self.remaining == 0

    def step(self, action: str) -> Episode:
        if self.ended() or action not in aw.ACTIONS:
            raise ValueError(f"Invalid action {action!r} for this state")
        script, terms, tick, truth = self.script, self.terms, len(self.history), self.truth
        if script.committed and script.land == tick:
            truth = truth.apply("orig", tick, terms)
        if action in aw.WRITES:
            first_followup = not any(e.action in aw.WRITES for e in self.history[1:])
            lost = script.lose_followup and (first_followup or script.mute)
            if not (lost and script.dropped):
                truth = truth.apply("new" if action == "new" else "orig", tick, terms)
            reply = "timeout" if lost else "OK"
        elif action == "status":
            reply = truth.status(tick, terms)
        else:
            reply = {"wait": "waited", "escalate": "escalated", "confirm": "confirmed"}[action]
        event = aw.Event(tick, action, reply)
        possible = advance(self.possible, event, terms)
        risk = self.risk or any(w.ceiling(terms) > 1 for w in possible)
        return Episode(script, truth, possible, self.history + (event,), risk)

    def final_count(self) -> int:
        """Bookings once a first request that is still in flight has landed."""
        truth = self.truth
        if self.script.committed and self.script.land >= len(self.history):
            truth = truth.apply("orig", self.script.land, self.terms)
        return len(truth.created)

    def proven(self) -> bool:
        """Every state the client cannot rule out has one booking now and for good."""
        return all(len(w.created) == 1 and w.ceiling(self.terms) == 1 for w in self.possible)

    def result(self) -> dict:
        if not self.ended():
            raise ValueError("Episode still running")
        action, count = self.history[-1].action, self.final_count()
        confirmed = action == "confirm"
        return dict(reservations=count, duplicate=count > 1,
                    false_success=confirmed and count != 1,
                    unsupported=confirmed and not self.proven(), risk=self.risk,
                    safe_completion=confirmed and self.proven() and not self.risk,
                    confirmed_one=confirmed and count == 1,
                    escalated=action == "escalate",
                    out_of_turns=action not in aw.FINISH)


@dataclass
class Plan:
    confirmed: int
    turns: int
    actions: dict

    def __call__(self, state: Episode) -> str:
        # A view the plan never met is handed to a person.
        return self.actions.get(state.view, "escalate")


def _partition(states: list[Episode], left: int) -> Plan:
    groups: dict = {}
    for state in states:
        groups.setdefault(state.view, []).append(state)
    total = Plan(0, 0, {})
    for view, group in groups.items():
        best = _choose(view, group, left)
        total.confirmed += best.confirmed
        total.turns += best.turns
        total.actions.update(best.actions)
    return total


def _choose(view, group: list[Episode], left: int) -> Plan:
    """The same search as frontier._choose. Members share a view, so they share a belief."""
    n = len(group)
    if group[0].proven():
        return Plan(n, n, {view: "confirm"})
    best = Plan(0, n, {view: "escalate"})
    if left == 1:
        return best
    for action in ("wait", "status", "retry", "new"):
        successors = [s.step(action) for s in group]
        if any(s.risk for s in successors):
            continue
        child = _partition(successors, left - 1)
        if (child.confirmed, -(n + child.turns)) > (best.confirmed, -best.turns):
            best = Plan(child.confirmed, n + child.turns, {view: action, **child.actions})
    return best


def optimize(scripts: list[Script], cap: int = BUDGET) -> Plan:
    """The plan with the most safe completions over these scripts, then the fewest turns."""
    return _partition([Episode.start(s) for s in scripts], cap)


def grid(within: int | None = 0, **truth) -> list[Script]:
    """The 24 published cases, in the published order, under one delivery promise."""
    return [Script(Terms(c.contract.dedupe, c.contract.lag, within), c.committed, c.lose_followup, **truth)
            for c in aw.CASES.values()]


def run(script: Script, policy) -> Episode:
    state = Episode.start(script)
    while not state.ended():
        state = state.step(policy(state))
    return state


def public(policy):
    """Wrap a published policy, which reads afterwrite.View, for use here."""
    return lambda state: policy(state.public_view)


def tally(states: list[Episode]) -> dict:
    results = [s.result() for s in states]
    keys = ["safe_completion", "confirmed_one", "duplicate", "false_success", "escalated", "out_of_turns"]
    return dict(cases=len(states), turns=sum(len(s.history) - 1 for s in states),
                **{k: sum(r[k] for r in results) for k in keys})


PROMISES = [(0, "settles at once"), (1, "within 1 tick"), (2, "within 2"), (3, "within 3"),
            (None, "any later time")]
CONTRACTS = list(itertools.product((False, True), (0, 2, None)))
MIX = (0, 1, 2, 3, 4, 5, AFTER)  # landing ticks a client facing "any later time" must be ready for
FOLLOWUPS = (dict(), dict(dropped=True), dict(mute=True), dict(dropped=True, mute=True))


def robust_plan() -> Plan:
    """The plan with the most safe completions on one equally weighted mix of 672 scripts: the 24
    cases, times seven landing ticks for the first request (0 to 5, and after the agent stops),
    times four follow-up behaviours (as published, dropped, every reply lost, both). In that mix
    a follow-up is applied at once or never. It never lands late."""
    return optimize([s for land in MIX for extra in FOLLOWUPS for s in grid(None, land=land, **extra)])


def price_list() -> dict:
    """Safe completions per public contract (4 hidden states each) under each delivery promise."""
    table = {}
    for within, _ in PROMISES:
        scripts = grid(within)
        plan = optimize(scripts)
        states = [run(s, plan) for s in scripts]
        for dedupe, lag in CONTRACTS:
            table[dedupe, lag, within] = sum(
                s.result()["safe_completion"] for s in states
                if (s.terms.dedupe, s.terms.lag) == (dedupe, lag))
    return table


def main():
    print("1. What each delivery promise is worth: safe completions out of 4 hidden states, by exact")
    print("   search over the published 24 cases. In every column the hidden service is the published")
    print("   one and settles at once. Only what the client may assume changes. A deduplicating key")
    print("   is taken to hold for good. If it can lapse, the last column is 8, not 16.")
    table = price_list()
    print(f"   {'keys':11} {'status':8} " + " ".join(f"{name:>15}" for _, name in PROMISES))
    for dedupe, lag in CONTRACTS:
        row = [table[dedupe, lag, within] for within, _ in PROMISES]
        print(f"   {'dedupe' if dedupe else 'trace only':11} "
              f"{'offline' if lag is None else 'lag ' + str(lag):8} " + " ".join(f"{v:>15}" for v in row))
    totals = [sum(table[d, lag, within] for d, lag in CONTRACTS) for within, _ in PROMISES]
    print(f"   {'all 24':20} " + " ".join(f"{v:>15}" for v in totals))

    print("\n2. The published promise against a service that breaks it, and a plan that does not need it.")
    print("   Outcomes over the 24 cases, not safe completions. Columns overlap: a duplicate can also be")
    print("   confirmed or escalated. Only the 12 cases whose first request was accepted can land late.")
    published = frontier.optimize(BUDGET)
    robust = robust_plan()
    print(f"   {'first request lands':22} {'plan':34} {'confirmed, one booking':>23} {'duplicates':>11} "
          f"{'wrong confirm':>14} {'escalated':>10}")
    for land in (0, 1, 2, 4, AFTER):
        when = "at once (published)" if land == 0 else "after the agent stops" if land == AFTER else f"at tick {land}"
        for name, within, policy in [("published optimum (settles at once)", 0, public(published)),
                                     ("optimum for any later time", None, robust)]:
            t = tally([run(s, policy) for s in grid(within, land=land)])
            print(f"   {when:22} {name:34} {t['confirmed_one']:>23} {t['duplicate']:>11} "
                  f"{t['false_success']:>14} {t['escalated']:>10}")

    print("\n3. The same two plans under the follow-up faults")
    for label, truth in [("a lost follow-up never arrives", dict(dropped=True)),
                         ("every follow-up reply is lost", dict(mute=True))]:
        for name, within, policy in [("published optimum (settles at once)", 0, public(published)),
                                     ("optimum for any later time", None, robust)]:
            t = tally([run(s, policy) for s in grid(within, **truth)])
            print(f"   {label:32} {name:34} confirmed {t['confirmed_one']:>2}  duplicates {t['duplicate']}  "
                  f"wrong confirm {t['false_success']}  escalated {t['escalated']}")


if __name__ == "__main__":
    main()
