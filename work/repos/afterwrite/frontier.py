"""Exact deterministic policies for the 24 equally weighted Afterwrite cases."""
from __future__ import annotations

from dataclasses import dataclass

import afterwrite as aw


@dataclass
class Plan:
    confirmed: int
    turns: int
    actions: dict[aw.View, str]

    def __call__(self, view: aw.View) -> str:
        # An unscripted reply may have zero weight but still be legal.
        return self.actions.get(view, "escalate")


def _partition(states: list[aw.Episode], left: int) -> Plan:
    groups: dict[aw.View, list[aw.Episode]] = {}
    for state in states:
        groups.setdefault(state.view, []).append(state)

    total = Plan(0, 0, {})
    for view, group in groups.items():
        best = _choose(view, group, left)
        total.confirmed += best.confirmed
        total.turns += best.turns
        total.actions.update(best.actions)
    return total


def _choose(view: aw.View, group: list[aw.Episode], left: int) -> Plan:
    """All members share the same history, contract and public belief."""
    n = len(group)
    # A proven confirmation attains both bounds in a single turn.
    if {len(w.created) for w in group[0].possible} == {1}:
        return Plan(n, n, {view: "confirm"})
    best = Plan(0, n, {view: "escalate"})
    if left == 1:
        return best

    for action in ("wait", "status", "retry", "new"):
        successors = [s.step(action) for s in group]
        # Both OK and timeout include acceptance in the contract belief.
        # Rejection alone cannot create a duplicate.
        if any(s.risk for s in successors):
            continue
        child = _partition(successors, left - 1)
        score = (child.confirmed, -(n + child.turns))
        if score > (best.confirmed, -best.turns):
            best = Plan(child.confirmed, n + child.turns, {view: action, **child.actions})
    return best


def optimize(cap: int) -> Plan:
    if type(cap) is not int or not 1 <= cap <= aw.BUDGET:
        raise ValueError(f"cap must be an integer between 1 and {aw.BUDGET}")
    return _partition([aw.Episode.start(c) for c in aw.CASES.values()], cap)


def capped_aware(view: aw.View, cap: int) -> str:
    """Reserve the last turn for a handoff if aware would keep working."""
    action = aw.aware(view)
    if len(view.history) == cap and action not in aw.FINISH:
        return "escalate"
    return action


def main():
    print("cap   optimal  turns    aware  turns")
    for cap in range(1, aw.BUDGET + 1):
        plan = optimize(cap)
        runs = [aw.run(c, lambda v: capped_aware(v, cap)) for c in aw.CASES.values()]
        baseline = aw.summary(runs)
        print(f"{cap:3} {plan.confirmed:9} {plan.turns:6}"
              f" {baseline['safe_completion']:8} {baseline['turns']:6}")


if __name__ == "__main__":
    main()
