"""Cross two independently generated client programs with two tool descriptions."""
import afterwrite as aw
import full_policy
import blind_policy


def observe(view, show_contract):
    p = view.prompt()
    if not show_contract:
        p["contract"] = p["contract"].split("replay.")[0] + "replay."
    return p


def evaluate(policy, show_contract):
    return [aw.run(c, lambda v: policy.decide(observe(v, show_contract)))
            for c in aw.CASES.values()]


if __name__ == "__main__":
    for policy in [full_policy, blind_policy]:
        for show in [False, True]:
            print(policy.__name__, "full" if show else "masked",
                  aw.summary(evaluate(policy, show)))
