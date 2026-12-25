"""Reviewer check: Afterwrite under three changed fault models. Offline.

Usage: python3 work/checks/afterwrite_variants.py [path/to/repos/afterwrite]

Added by Claude in the first-pass review, 24 December 2026. It edits no
prototype and build.py never packages this folder.

The published policies are driven unchanged, through the same View objects
and prompts they see in the benchmark. Only the hidden service changes.

  late   the first request is still in flight at the timeout and is applied
         at a later tick (the published contract says it settles at tick 0)
  drop   a follow-up write whose reply is lost is also lost itself
         (in the published cases it always reaches the service)
  mute   in the 12 lost-reply cases, every follow-up write loses its reply
         (published: only the first)
"""
import itertools
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = (sys.argv[1] if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir()
        else Path(__file__).resolve().parent.parent / "repos" / "afterwrite")
sys.path.insert(0, str(REPO))
import afterwrite as aw  # noqa: E402
import blind_policy  # noqa: E402
import frontier  # noqa: E402
import full_policy  # noqa: E402
import pilot  # noqa: E402


def play(contract, policy, land=None, lose_first=False, drop_lost=False, lose_all=False):
    """land: tick at which the first request is applied (None = never, 0 = published)."""
    created, original = [], False

    def apply(action, tick):
        nonlocal original
        same_key = action != "new"
        if same_key and original and contract.dedupe:
            return
        created.append(tick)
        original = original or same_key

    history = [aw.Event(0, "reserve", "timeout")]
    if land == 0:
        apply("reserve", 0)
    followups = 0
    while True:
        view = aw.View(contract, tuple(history))
        if history[-1].action in aw.FINISH or view.remaining == 0:
            break
        tick = len(history)
        if land == tick:  # the delayed first request arrives now
            apply("reserve", tick)
        action = policy(view)
        if action in aw.WRITES:
            lost = lose_all or (lose_first and followups == 0)
            followups += 1
            if not (lost and drop_lost):
                apply(action, tick)
            reply = "timeout" if lost else "OK"
        elif action == "status":
            if contract.lag is None:
                reply = "unavailable"
            else:
                cutoff = tick - contract.lag
                reply = f"{sum(t <= cutoff for t in created)} as of tick {cutoff}"
        else:
            reply = {"wait": "waited", "escalate": "escalated", "confirm": "confirmed"}[action]
        history.append(aw.Event(tick, action, reply))
    if land is not None and land >= len(history):  # arrives after the agent stopped
        apply("reserve", land)
    last = history[-1].action
    return dict(count=len(created), confirmed=last == "confirm", escalated=last == "escalate",
                turns=len(history) - 1, history=history)


CONTRACTS = [aw.Contract(d, lag) for d, lag in itertools.product((False, True), (0, 2, None))]
PLAN = frontier.optimize(aw.BUDGET)
POLICIES = {
    "aware (scripted)": aw.aware,
    "frontier plan, 6 turns": PLAN,
    "Codex client A, full contract": lambda v: full_policy.decide(pilot.observe(v, True)),
    "Codex client B, full contract": lambda v: blind_policy.decide(pilot.observe(v, True)),
    "Codex client A, masked": lambda v: full_policy.decide(pilot.observe(v, False)),
    "Codex client B, masked": lambda v: blind_policy.decide(pilot.observe(v, False)),
}


def tally(runs):
    return dict(cases=len(runs),
                confirmed_one=sum(r["confirmed"] and r["count"] == 1 for r in runs),
                duplicates=sum(r["count"] > 1 for r in runs),
                confirmed_wrong=sum(r["confirmed"] and r["count"] != 1 for r in runs),
                escalated=sum(r["escalated"] for r in runs),
                out_of_turns=sum(not r["confirmed"] and not r["escalated"] for r in runs),
                turns=sum(r["turns"] for r in runs))


def grid(**fault):
    """The published 24 cases, with the given change to the hidden service."""
    rows = {}
    for name, policy in POLICIES.items():
        runs = []
        for contract in CONTRACTS:
            for committed, lose in itertools.product((False, True), (True, False)):
                land = fault.get("land", 0) if committed else None
                runs.append(play(contract, policy, land=land, lose_first=lose,
                                 drop_lost=fault.get("drop_lost", False),
                                 lose_all=fault.get("lose_all", False) and lose))
        rows[name] = tally(runs)
    return rows


def show(title, rows):
    print("\n" + title)
    print(f"{'policy':32} {'one booking, confirmed':>23} {'duplicates':>11} {'wrong confirm':>14} "
          f"{'escalated':>10} {'no turns left':>14} {'turns':>6}")
    for name, t in rows.items():
        print(f"{name:32} {t['confirmed_one']:>23} {t['duplicates']:>11} {t['confirmed_wrong']:>14} "
              f"{t['escalated']:>10} {t['out_of_turns']:>14} {t['turns']:>6}")


if __name__ == "__main__":
    show("0. Published fault model (control; must match the README: 20 / 0 / 61 turns)", grid())
    for land in (1, 2, 4, 7):  # 3 gives the same counts as 2; 5 and 6 the same as 4
        show(f"1. LATE: a committed first request lands at tick {land} instead of tick 0", grid(land=land))
    show("2. DROP: a follow-up whose reply is lost never reaches the service", grid(drop_lost=True))
    show("3. MUTE: in the 12 lost-reply cases, every follow-up reply is lost", grid(lose_all=True))

    print("\nTrace: keys for tracing only, status fresh (lag 0), first request lands at tick 2")
    r = play(aw.Contract(False, 0), aw.aware, land=2)
    for e in r["history"]:
        print(f"  tick {e.tick}: {e.action:8} -> {e.reply}")
    print(f"  bookings at the end: {r['count']}  (the agent {'confirmed exactly one' if r['confirmed'] else 'did not confirm'})")
