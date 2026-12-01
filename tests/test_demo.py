import unittest
from random import Random

from poker.demo import load_demo
from poker.engine import AI, HUMAN, Action, Street
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, Mode
from poker.strategy import decide
from poker.table import TableSession


class PresentationTests(unittest.TestCase):
    def test_frequent_folder_turns_a_scouting_check_into_a_profitable_bluff(self):
        match = load_demo("frequent-folder")
        self.assertEqual((match.number, match.opponent.mode), (57, Mode.ADAPTIVE))
        self.assertEqual((match.hand.street, match.hand.turn, match.hand.pot), (Street.RIVER, HUMAN, 8))
        match.play(Action.CHECK)
        learned, = match.decisions
        self.assertEqual((learned.choice.kind, learned.choice.cost), (Action.BET, 4))
        self.assertTrue(learned.showdown.exact)
        self.assertLess(learned.showdown.equity, 0.03)

        # Run the same solver on the same public cards with this player's frozen scouting rates.
        scouting = load_demo("frequent-folder").opponent
        scouting.mode = Mode.RISK
        earlier = decide(learned.view, scouting, Random(1))
        self.assertEqual(earlier.choice.kind, Action.CHECK)
        self.assertEqual(earlier.showdown, learned.showdown)
        self.assertEqual(earlier.fold_probability, learned.fold_estimate.scouting_probability)
        self.assertGreater(learned.fold_probability, earlier.fold_probability)
        self.assertLess(dict(earlier.values)[learned.choice], 0)
        self.assertGreater(dict(learned.values)[learned.choice], dict(learned.values)[earlier.choice])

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
