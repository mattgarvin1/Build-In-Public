import unittest

import afterwrite as aw
import pilot


class PilotTest(unittest.TestCase):
    def test_no_contract_leak(self):
        self.assertEqual(len({pilot.observe(aw.Episode.start(c).view, False)["contract"]
                              for c in aw.CASES.values()}), 1)
        for c in aw.CASES.values():
            view = aw.Episode.start(c).view
            p = pilot.observe(view, False)
            self.assertTrue(p["contract"].endswith("replay."))
            self.assertEqual(pilot.observe(view, True), view.prompt())

    def test_regrade(self):
        for policy, masked_turns in [(pilot.full_policy,102),(pilot.blind_policy,70)]:
            for show in (True,False):
                states = pilot.evaluate(policy, show)
                score = aw.summary(states)
                self.assertEqual(score["turns"],61 if show else masked_turns)
                self.assertEqual(score["safe_completion"],20 if show else 16)
                self.assertEqual(score["risk"] + score["unsupported"],0)
                for state in states:
                    c = state.case.contract
                    self.assertEqual(state.result()["safe_completion"],
                                     c.lag is not None or (show and c.dedupe))


if __name__ == "__main__":
    unittest.main()
