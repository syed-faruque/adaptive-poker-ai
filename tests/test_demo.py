import unittest

from poker.demo import load_demo
from poker.engine import AI, HUMAN, Action, Street
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, Mode
from poker.table import TableSession


class PresentationTests(unittest.TestCase):
    def test_identical_river_changes_from_fold_to_call_on_learned_evidence(self):
        early = load_demo("before-bluffs")
        late = load_demo("frequent-bluffer")
        self.assertEqual(early.hand.view(AI), late.hand.view(AI))
        self.assertEqual(early.hand.view(HUMAN), late.hand.view(HUMAN))
        self.assertEqual(early.opponent.scouting_turns, late.opponent.scouting_turns)
        self.assertEqual((early.number, late.number), (13, 65))
        self.assertEqual((early.opponent.mode, late.opponent.mode), (Mode.RISK, Mode.ADAPTIVE))
        self.assertGreaterEqual(late.opponent.responses[Action.RAISE], ADAPTIVE_RAISES)
        self.assertEqual(len(late.opponent.samples), late.opponent.responses.total())
        for match, action in ((early, Action.FOLD), (late, Action.CALL)):
            hand = match.hand
            self.assertEqual((hand.street, hand.turn, hand.pot), (Street.RIVER, HUMAN, 20))
            self.assertEqual(hand.wager_range().pot_fraction(1, 1), 20)
            self.assertEqual(sum(hand.stacks) + hand.pot, 400)
            match.play(Action.BET, 20)
            self.assertIsNotNone(hand.result)
            d, = match.decisions
            self.assertEqual(d.choice.kind, action)
            self.assertTrue(d.showdown.exact)
            self.assertEqual(d.showdown.equity > 1/3, action == Action.CALL)
        evidence = late.decisions[-1].range_reads[-1]
        self.assertEqual((evidence.shown_weak, evidence.shown), (5, 6))
        self.assertEqual(late.hand.result.winners, (AI,))

    def test_normal_controls_and_later_learning_are_isolated_from_the_saved_position(self):
        first = load_demo("frequent-bluffer")
        other = load_demo("frequent-bluffer")
        samples = tuple(other.opponent.betting_turns)
        first.play(Action.CHECK)
        self.assertIsNotNone(first.hand.result)
        self.assertEqual(first.decisions, [])
        first.next_hand()
        self.assertEqual(first.number, 66)
        self.assertNotEqual(tuple(first.opponent.betting_turns), samples)
        self.assertEqual(tuple(other.opponent.betting_turns), samples)
        other.play(Action.BET, 20)
        replay = load_demo("frequent-bluffer")
        replay.play(Action.BET, 20)
        self.assertEqual(replay.decisions, other.decisions)
        self.assertEqual(replay.hand.result, other.hand.result)

    def test_leaving_a_demo_restores_the_live_match_ledger_and_remaining_clock(self):
        now = 50.0
        live = Match(deal_seed=3, simulation_seed=4, budget=24)
        table = TableSession(live, clock=lambda: now)

        def send(op, **fields):
            return table.dispatch({"revision": table.revision, "op": op, **fields})

        self.assertTrue(send("act", kind="fold"))
        self.assertTrue(send("next"))
        self.assertTrue(send("extra"))
        now += 17
        previous = table.view()
        self.assertFalse(send("load_demo", key="missing"))
        self.assertTrue(send("load_demo", key="frequent-bluffer"))
        demo = table.view()
        self.assertIsNone(demo["clock"]["seconds"])
        self.assertEqual(demo["ledger"], [])
        self.assertEqual(demo["seats"][AI]["cards"], [])
        self.assertEqual(demo["demo"]["bluff"], 20)
        now += 600
        self.assertFalse(send("timeout"))
        self.assertFalse(send("extra"))
        self.assertFalse(send("act", kind="check", revision=previous["revision"]))
        self.assertTrue(send("act", kind="bet", total=20))
        self.assertEqual(len(table.view()["review"]["cards"]), 2)
        self.assertTrue(send("next"))
        self.assertFalse(table.view()["demo"]["checkpoint"])
        self.assertTrue(send("load_demo", key="before-bluffs"))
        self.assertTrue(send("return_game"))
        self.assertIs(table.match, live)
        self.assertEqual(table.view(), {**previous, "revision": table.revision})
