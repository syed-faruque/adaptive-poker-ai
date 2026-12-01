import unittest

from poker.engine import AI, HUMAN, Action, Event, Street
from poker.match import Match
from poker.opponent import Wager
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
