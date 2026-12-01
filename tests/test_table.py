import unittest
from unittest.mock import patch

from poker.engine import AI, HUMAN, Action, Event, Street
from poker.equity import Showdown
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, SCOUT_HANDS, Wager
from poker.table import EXTRA_SECONDS, TURN_SECONDS, TableSession, _recent_ai_moves


class TableSessionTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.table = TableSession(Match(deal_seed=3, simulation_seed=4, budget=24), clock=lambda: self.now)

    def send(self, op, **args):
        return self.table.dispatch({"op": op, "revision": self.table.revision, **args})

    def test_clock_extension_is_once_per_turn_and_actual_time_wins(self):
        self.now += 10
        self.assertTrue(self.send("extra"))
        self.assertEqual(self.table.seconds_left(), TURN_SECONDS - 10 + EXTRA_SECONDS)
        self.assertFalse(self.send("extra"))
        self.assertFalse(self.send("timeout"))
        self.now += 81
        self.assertTrue(self.send("act", kind="raise", total=200))
        self.assertEqual(self.table.match.hand.result.winners, (AI,))
        self.assertIn("automatic fold", self.table.view()["notice"])
        self.assertFalse(self.send("extra"))
        self.assertTrue(self.send("next"))
        self.assertFalse(self.table.view()["clock"]["extended"])

    def test_timeout_checks_for_free_and_excludes_forced_training_labels(self):
        hand = self.table.match.hand
        hand.act(Action.CALL)
        hand.act(Action.CHECK)
        hand.act(Action.CHECK)
        self.assertEqual(hand.turn, HUMAN)
        self.now += TURN_SECONDS
        self.assertTrue(self.send("timeout"))
        self.assertTrue(any(event.kind == Action.CHECK and event.seat == HUMAN for event in hand.history))
        pending = Wager(Action.RAISE, (0, 0.4, 0.35, 1))
        for op in ["timeout", "stop"]:
            with self.subTest(op=op):
                match = Match(deal_seed=5, simulation_seed=2, budget=16)
                match._awaiting_reply = pending
                self.table = TableSession(match, clock=lambda: self.now)
                if op == "timeout":
                    self.now += TURN_SECONDS
                self.assertTrue(self.send(op))
                self.assertEqual(len(match.opponent.samples), 0)

    def test_stop_and_restart_clear_old_history_and_do_not_reapply_stale_events(self):
        self.assertTrue(self.send("act", kind="fold"))
        self.assertTrue(self.send("next"))
        self.assertEqual(len(self.table.archive), 1)
        self.assertTrue(self.send("stop"))
        self.assertEqual(self.table.status, "stopped")
        self.assertFalse(self.send("next"))
        old_revision = self.table.revision
        self.assertTrue(self.send("new"))
        self.assertEqual(self.table.match.number, 1)
        self.assertEqual(self.table.view()["ledger"], [])
        self.assertFalse(self.table.dispatch({"op": "stop", "revision": old_revision}))
        self.assertEqual(self.table.status, "playing")

    def test_ai_indicator_uses_actual_amounts_and_keeps_both_streets(self):
        events = [
            Event(Street.PREFLOP, AI, "big blind", 2, 2),
            Event(Street.PREFLOP, HUMAN, "raise", 11, 12),
            Event(Street.PREFLOP, AI, "call", 10, 12),
            Event(Street.FLOP, None, "deal", cards=(1, 3, 7)),
            Event(Street.FLOP, AI, "bet", 7, 7),
        ]
        self.assertEqual(_recent_ai_moves(events[:2]), [])
        self.assertEqual(_recent_ai_moves(events), [
            {"kind": "call", "street": "Preflop", "text": "Called 10"},
            {"kind": "bet", "street": "Flop", "text": "Bet 7"}])
        events.extend([Event(Street.FLOP, HUMAN, "raise", 18, 18), Event(Street.FLOP, AI, "raise", 23, 30)])
        self.assertEqual(_recent_ai_moves(events), [{"kind": "raise", "street": "Flop", "text": "Raised to 30"}])
        events.extend([Event(Street.FLOP, HUMAN, "raise", 24, 42), Event(Street.FLOP, AI, "fold")])
        self.assertEqual(_recent_ai_moves(events)[-1]["text"], "Folded")

    def test_ai_fold_reveals_cards_and_archives_the_actual_decision(self):
        self.assertIsNone(self.table.view()["review"])
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(39, 40, 21)):
            self.send("act", kind="raise", total=12)
        data = self.table.view()
        self.assertFalse(data["showdown"])
        self.assertEqual(data["review"]["ending"], "Poker AI folded")
        self.assertEqual(len(data["review"]["cards"]), 2)
        d = data["decisions"][0]
        self.assertEqual((d["choice"], d["analysis"]["to_call"], d["analysis"]["pot"]), ("Fold", 10, 14))
        self.assertIn("39.00%", d["analysis"]["reason"])
        self.assertIn("40%", d["analysis"]["reason"])
        self.assertEqual(d["analysis"]["board"], [])
        self.send("next")
        archived = self.table.view()["ledger"][0]
        self.assertEqual((archived["review"], archived["decisions"]), (data["review"], data["decisions"]))

    def test_signals_are_captured_before_the_move_and_hidden_until_settlement(self):
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(50, 10, 40)):
            self.send("act", kind="raise", total=8)
            live = self.table.view()
            self.assertIsNone(live["review"])
            self.assertEqual(live["seats"][AI]["cards"], [])
            self.assertTrue(live["decisions"])
            self.assertTrue(all("analysis" not in d for d in live["decisions"]))
            for _ in range(3):
                self.assertTrue(self.send("act", kind="check"))
            self.assertIsNotNone(self.table.match.hand.result)
        steps = self.table.view()["decisions"]
        self.assertEqual([len(d["analysis"]["board"]) for d in steps], [0, 3, 4, 5])
        self.assertEqual([d["analysis"]["to_call"] for d in steps], [6, 0, 0, 0])
        self.assertIn("call threshold", steps[0]["analysis"]["reason"])
        self.assertIn("free", steps[-1]["analysis"]["reason"])
        self.assertEqual(steps[0]["analysis"]["legal"], ["Fold", "Call 6", "Raise to 14"])

    def test_expected_value_explanation_matches_frozen_policy_and_training_label(self):
        opp = self.table.match.opponent
        opp.begin_hand(SCOUT_HANDS + 1)
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(40, 20, 40)):
            self.send("act", kind="raise", total=4)
            self.send("act", kind="fold")
        d = self.table.view()["decisions"][0]
        a = d["analysis"]
        self.assertEqual(d["choice"], "Raise to 6")
        self.assertIn("+3.40", a["reason"])
        self.assertEqual((a["opponent"]["fold_net"], a["opponent"]["call_net"]), (6, 2))
        self.assertIn("default fold rate", a["opponent"]["source"])
        self.assertIn("recorded a fold example", a["reply"])
        self.assertEqual(self.table.view()["review"]["replies"], 1)

    def test_adaptive_review_keeps_the_prediction_from_before_the_reply(self):
        opp = self.table.match.opponent
        wager = Wager(Action.RAISE, (0, .4, .35, 1))
        for i in range(ADAPTIVE_RAISES):
            opp.observe(wager, Action.FOLD if i % 2 else Action.CALL)
        opp.begin_hand(SCOUT_HANDS + 1)
        opp.begin_hand(SCOUT_HANDS + 2)
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(99, 1, 0)):
            self.send("act", kind="raise", total=4)
            predicted = self.table.view()["decisions"][0]["fold"]
            self.send("act", kind="fold")
        d = self.table.view()["decisions"][0]
        self.assertEqual(d["fold"], predicted)
        self.assertIn(f"PyTorch model used {ADAPTIVE_RAISES} recent labeled replies", d["analysis"]["opponent"]["source"])
        self.assertEqual(len(opp.samples), ADAPTIVE_RAISES + 1)

    def test_timeout_and_stopping_reveal_hands_without_training(self):
        self.now += TURN_SECONDS
        self.send("timeout")
        result = self.table.view()
        self.assertEqual(len(result["review"]["cards"]), 2)
        self.assertEqual(result["review"]["replies"], 0)
        self.send("next")
        self.send("stop")
        self.assertEqual(len(self.table.view()["seats"][AI]["cards"]), 2)
        self.send("new")
        self.assertIsNone(self.table.view()["review"])
        self.assertEqual(self.table.view()["seats"][AI]["cards"], [])
