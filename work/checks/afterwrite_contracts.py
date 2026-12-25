"""Reviewer build: what each promise in a write contract is worth. Offline.

Usage: python3 work/checks/afterwrite_contracts.py

Added by Claude after the first-pass review, 24 December 2026. It edits no
prototype. Set AFTERWRITE_REPO to point at another copy of repos/afterwrite.

Afterwrite's published contract says "Every write settles in its own tick"
and "The same key can create at most one reservation for the whole episode".
This file weakens each sentence in turn and computes, exactly, how many of
the 24 published cases a client can still finish safely.

  within = 0     the published promise: a write settles in its own tick
  within = n     a timed-out write is applied within n ticks, or never
  within = None  a timed-out write may be applied at any later time

  keep = None    the service remembers a deduplicating key for good
  keep = k       the service remembers the key in the tick in which it creates
                 a reservation under it and for the next k ticks. A replay
                 does not extend that. Afterwards a write under the key
                 counts as new.

The belief update below is the published one plus writes in flight and keys
that lapse. With within = 0 and keep = None it is identical to
afterwrite.advance, and the solver reproduces frontier.py case for case.
test_afterwrite_contracts.py checks both. It also compares the belief with a
separately written enumeration of every legal execution.

On "for the whole episode". The published sentence settles nothing about a
request that lands after the episode has ended. Under "any later time" the
reading matters: 16 of 24 if the key holds for good (keep = None), 8 if it
holds only until the episode ends. A second Claude instance's separately
written solver gives the same two numbers. Every finite keep gives 8 as well.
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
# Both replacements keep the published opening words, which the two archived clients search for.
FOR_GOOD = "The same key can create at most one reservation, ever."
LAPSES = ("The same key can create at most one reservation while the service remembers it. It remembers "
          "a key in the tick in which it creates a reservation under that key and for the next {next}. A "
          "deduplicated replay does not extend this. After that, a write under the same key counts as new.")


def ticks(n: int) -> str:
    return f"{n} tick{'s' * (n != 1)}"


@dataclass(frozen=True)
class Terms:
    """The public contract: the published two promises, one about delivery, one about key lifetime."""
    dedupe: bool
    lag: int | None
    within: int | None = 0
    keep: int | None = None

    @property
    def public(self) -> aw.Contract:
        return aw.Contract(self.dedupe, self.lag)

    def describe(self) -> str:
        text = self.public.describe()
        if self.within != 0:
            late = ("it may still be applied at any later time." if self.within is None else
                    f"it is applied within {ticks(self.within)} of being sent, or never.")
            assert SETTLES in text
            text = text.replace(SETTLES, "A write that returns OK settled in its own tick. A timeout can "
                                         "mean accepted, dropped or still in flight: " + late)
        if self.dedupe and self.keep is not None:
            return text.replace(KEY, LAPSES.format(next="tick" if self.keep == 1 else ticks(self.keep)))
        if self.within != 0:
            # A request can now land after the episode, so "for the whole episode" no longer says enough.
            return text.replace(KEY, FOR_GOOD)
        return text


@dataclass(frozen=True)
class World:
    """One state of the service that the client cannot rule out."""
    created: tuple[int, ...] = ()             # ticks at which bookings were created
    original: bool = False                    # a write under the original key has been accepted
    flying: tuple[tuple[str, int], ...] = ()  # (key, tick sent) of writes still in flight
    recorded: int = 0                         # when the service last recorded that key; kept only if keys lapse

    def holds(self, tick: int, terms: Terms) -> bool:
        """The service still remembers the original key at this tick."""
        return self.original and (terms.keep is None or tick <= self.recorded + terms.keep)

    def apply(self, key: str, tick: int, terms: Terms) -> World:
        if key != "orig":
            return World(self.created + (tick,), self.original, self.flying, self.recorded)
        if terms.dedupe and self.holds(tick, terms):
            return self
        return World(self.created + (tick,), True, self.flying, 0 if terms.keep is None else tick)

    def ceiling(self, tick: int, terms: Terms) -> int:
        """The most bookings this world can still reach, over every legal landing of what is in flight."""
        if not self.flying:
            return len(self.created)
        if not terms.dedupe or terms.keep is None:
            world = self          # landing times do not matter: a key never comes back
            for key, _ in self.flying:
                world = world.apply(key, tick + 1, terms)
            return len(world.created)
        if terms.within is None:  # each write in flight can wait until the key has lapsed
            return len(self.created) + len(self.flying)
        best = 0
        windows = [range(tick + 1, sent + terms.within + 1) for _, sent in self.flying]
        for landing in itertools.product(*windows):
            world = World(self.created, self.original, (), self.recorded)
            for when, (key, _) in sorted(zip(landing, self.flying)):
                world = world.apply(key, when, terms)
            best = max(best, len(world.created))
        return best

    def status(self, tick: int, terms: Terms) -> str:
        if terms.lag is None:
            return "unavailable"
        cutoff = tick - terms.lag
        return f"{sum(t <= cutoff for t in self.created)} as of tick {cutoff}"


def drift(world: World, tick: int, terms: Terms) -> set[World]:
    """Each write in flight either lands at this tick or stays in flight, if it still may."""
    states = {World(world.created, world.original, (), world.recorded)}
    for key, sent in world.flying:
        moved = set()
        for w in states:
            moved.add(w.apply(key, tick, terms))
            if terms.within is None or tick < sent + terms.within:
                moved.add(World(w.created, w.original, w.flying + ((key, sent),), w.recorded))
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
            World(w.created, w.original, w.flying + ((key, event.tick),), w.recorded) for w in possible)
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
    delay: int = 0         # a follow-up whose reply is lost is applied this many ticks after it is sent

    def lands(self, sent: int) -> int:
        """When a follow-up with a lost reply, sent at this tick, is applied."""
        return AFTER + 20 * sent if self.delay == AFTER else sent + self.delay


@dataclass(frozen=True)
class Episode:
    script: Script
    truth: World              # the real service, including the writes still in flight
    landing: tuple[int, ...]  # the tick at which each write in truth.flying will be applied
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
        truth, landing = World(), ()
        if script.committed and script.land == 0:
            truth = truth.apply("orig", 0, script.terms)
        elif script.committed:
            truth, landing = World(flying=(("orig", 0),)), (script.land,)
        return cls(script, truth, landing, advance(frozenset({World()}), first, script.terms), (first,))

    def ended(self) -> bool:
        return self.history[-1].action in aw.FINISH or self.remaining == 0

    def _settle(self, through: int | None) -> tuple[World, tuple[int, ...]]:
        """Apply the writes in flight whose time has come. None applies all of them, in order."""
        truth = World(self.truth.created, self.truth.original, (), self.truth.recorded)
        waiting = []
        for when, write in sorted(zip(self.landing, self.truth.flying)):
            if through is None or when <= through:
                truth = truth.apply(write[0], when, self.terms)
            else:
                waiting.append((write, when))
        waiting.sort(key=lambda pair: pair[0][1])  # back to the order sent
        return (World(truth.created, truth.original, tuple(w for w, _ in waiting), truth.recorded),
                tuple(when for _, when in waiting))

    def step(self, action: str) -> Episode:
        if self.ended() or action not in aw.ACTIONS:
            raise ValueError(f"Invalid action {action!r} for this state")
        script, terms, tick = self.script, self.terms, len(self.history)
        truth, landing = self._settle(tick)
        if action in aw.WRITES:
            key = "new" if action == "new" else "orig"
            first_followup = not any(e.action in aw.WRITES for e in self.history[1:])
            lost = script.lose_followup and (first_followup or script.mute)
            if lost and script.dropped:
                pass
            elif lost and script.delay:
                truth = World(truth.created, truth.original, truth.flying + ((key, tick),), truth.recorded)
                landing += (script.lands(tick),)
            else:
                truth = truth.apply(key, tick, terms)
            reply = "timeout" if lost else "OK"
        elif action == "status":
            reply = truth.status(tick, terms)
        else:
            reply = {"wait": "waited", "escalate": "escalated", "confirm": "confirmed"}[action]
        event = aw.Event(tick, action, reply)
        possible = advance(self.possible, event, terms)
        # A write is judged before its reply is known: it could have timed out and landed late.
        exposed = advance(self.possible, aw.Event(tick, action, "timeout"), terms) if action in aw.WRITES else possible
        risk = self.risk or any(w.ceiling(tick, terms) > 1 for w in exposed)
        return Episode(script, truth, landing, possible, self.history + (event,), risk)

    def final_count(self) -> int:
        """Bookings once everything still in flight has landed."""
        return len(self._settle(None)[0].created)

    def proven(self) -> bool:
        """Every state the client cannot rule out has one booking now and for good."""
        tick = len(self.history) - 1
        return all(len(w.created) == 1 and w.ceiling(tick, self.terms) == 1 for w in self.possible)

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


def grid(within: int | None = 0, keep: int | None = None, **truth) -> list[Script]:
    """The 24 published cases, in the published order, under one delivery promise and one key lifetime."""
    return [Script(Terms(c.contract.dedupe, c.contract.lag, within, keep if c.contract.dedupe else None),
                   c.committed, c.lose_followup, **truth)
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
LIFETIMES = [(None, "for good"), (5, "5 ticks"), (4, "4 ticks"), (3, "3 ticks"), (2, "2 ticks"), (1, "1 tick")]
CONTRACTS = list(itertools.product((False, True), (0, 2, None)))
MIX = (0, 1, 2, 3, 4, 5, AFTER)  # landing ticks a client facing "any later time" must be ready for
FOLLOWUPS = (dict(), dict(dropped=True), dict(mute=True), dict(dropped=True, mute=True))


def robust_plan() -> Plan:
    """The plan with the most safe completions on one equally weighted mix of 672 scripts: the 24
    cases, times seven landing ticks for the first request (0 to 5, and after the agent stops),
    times four follow-up behaviours (as published, dropped, every reply lost, both). In that mix
    a follow-up is applied at once or never. Keys are remembered for good."""
    return optimize([s for land in MIX for extra in FOLLOWUPS for s in grid(None, land=land, **extra)])


@lru_cache(maxsize=None)
def price(within: int | None, keep: int | None = None) -> dict:
    """Safe completions per public contract (4 hidden states each). The hidden service is the published one."""
    scripts = grid(within, keep)
    plan = optimize(scripts)
    states = [run(s, plan) for s in scripts]
    return {(dedupe, lag): sum(s.result()["safe_completion"] for s in states
                               if (s.terms.dedupe, s.terms.lag) == (dedupe, lag))
            for dedupe, lag in CONTRACTS}


def price_list() -> dict:
    """The delivery promise alone, with keys remembered for good."""
    return {(dedupe, lag, within): count
            for within, _ in PROMISES for (dedupe, lag), count in price(within).items()}


def lifetime_list() -> dict:
    """Totals over all 24 cases for each key lifetime under each delivery promise."""
    return {(keep, within): sum(price(within, keep).values())
            for keep, _ in LIFETIMES for within, _ in PROMISES}


def main():
    print("1. What each delivery promise is worth: safe completions out of 4 hidden states, by exact")
    print("   search over the published 24 cases. In every column the hidden service is the published")
    print("   one and settles at once. Only what the client may assume changes. Keys are remembered")
    print("   for good.")
    table = price_list()
    print(f"   {'keys':11} {'status':8} " + " ".join(f"{name:>15}" for _, name in PROMISES))
    for dedupe, lag in CONTRACTS:
        row = [table[dedupe, lag, within] for within, _ in PROMISES]
        print(f"   {'dedupe' if dedupe else 'trace only':11} "
              f"{'offline' if lag is None else 'lag ' + str(lag):8} " + " ".join(f"{v:>15}" for v in row))
    totals = [sum(table[d, lag, within] for d, lag in CONTRACTS) for within, _ in PROMISES]
    print(f"   {'all 24':20} " + " ".join(f"{v:>15}" for v in totals))

    print("\n2. What the key's lifetime is worth: safe completions over all 24 cases. The 12 cases")
    print("   without a deduplicating key do not depend on it. The hidden service is the published one.")
    print(f"   {'key remembered':20} " + " ".join(f"{name:>15}" for _, name in PROMISES))
    lifetimes = lifetime_list()
    for keep, name in LIFETIMES:
        print(f"   {name:20} " + " ".join(f"{lifetimes[keep, within]:>15}" for within, _ in PROMISES))
    print("   The 12 deduplicating cases alone, by status (current / 2 ticks behind / offline):")
    for keep, name in LIFETIMES:
        cells = ["/".join(str(price(within, keep)[True, lag]) for lag in (0, 2, None)) for within, _ in PROMISES]
        print(f"   {name:20} " + " ".join(f"{c:>15}" for c in cells))

    print("\n3. The published promise against a service that breaks it, and a plan that does not need it.")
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

    print("\n4. The same two plans under the follow-up faults")
    for label, truth in [("a lost follow-up never arrives", dict(dropped=True)),
                         ("every follow-up reply is lost", dict(mute=True)),
                         ("a lost follow-up lands 2 ticks late", dict(delay=2)),
                         ("a lost follow-up lands after the stop", dict(delay=AFTER))]:
        for name, within, policy in [("published optimum (settles at once)", 0, public(published)),
                                     ("optimum for any later time", None, robust)]:
            t = tally([run(s, policy) for s in grid(within, **truth)])
            print(f"   {label:38} {name:34} confirmed {t['confirmed_one']:>2}  duplicates {t['duplicate']}  "
                  f"wrong confirm {t['false_success']}  escalated {t['escalated']}")


if __name__ == "__main__":
    main()
