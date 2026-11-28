import random
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from poker.engine import AI, HUMAN, Action, Hand
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, SCOUT_HANDS, Mode, Wager
from tests.test_engine import DealInOrder, check_down

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def markup(at, prefix):
    return next(e.proto.body for e in at.get("html") if e.proto.body.startswith(prefix))


class InterfaceTests(unittest.TestCase):
    def app(self, match=None):
        app = AppTest.from_file(APP, default_timeout=25)
        if match is not None:
            app.session_state["match"] = match
        app.run()
        self.assertFalse(app.exception)
        return app

    def test_folding_and_dealing_again_via_buttons(self):
        at = self.app()
        self.assertEqual([b.label for b in at.button], ["Fold", "Call 1", "Raise to 4"])
        self.assertIn("Scouting hand 1 of 12", markup(at, '<section class="panel strategy"'))
        self.assertEqual(markup(at, '<section class="felt"').count("Hidden opponent card"), 2)
        at.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.button[0].label, "Deal next hand")
        self.assertIn("Poker AI wins 3 chips", markup(at, '<div class="action-heading"'))
        self.assertEqual(markup(at, '<section class="felt"').count("Hidden opponent card"), 2)
        at.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state.match.number, 2)
        self.assertEqual(at.session_state.match.hand.button, AI)

    def test_checking_and_calling_to_showdown_shows_cards_and_odds(self):
        at = self.app(Match(deal_seed=3, simulation_seed=4, budget=32))
        at.button[1].click().run()
        self.assertIn("Showdown win chance", markup(at, '<section class="panel strategy"'))
        for _ in range(12):
            if at.session_state.match.hand.result is not None:
                break
            button = next(b for b in at.button if b.label == "Check" or b.label.startswith("Call "))
            button.click().run()
            self.assertFalse(at.exception)
        self.assertIsNotNone(at.session_state.match.hand.result.ranks)
        felt = markup(at, '<section class="felt"')
        self.assertNotIn("Hidden opponent card", felt)
        self.assertEqual(felt.count('class="playing-card '), 9)
        self.assertIn("Showdown", felt)
        self.assertIn("Deal next hand", [b.label for b in at.button])

    def test_risk_and_adaptive_display_every_legal_value_and_the_ai_choice(self):
        for adaptive in (False, True):
            with self.subTest(adaptive=adaptive):
                match = Match(deal_seed=9, simulation_seed=2, budget=48)
                if adaptive:
                    wager = Wager(Action.RAISE, (0, 0.4, 0.35, 1))
                    for i in range(ADAPTIVE_RAISES):
                        match.opponent.observe(wager, Action.CALL if i % 2 else Action.FOLD)
                # Advance via the same next-hand callback used by the interface.
                match.number = SCOUT_HANDS + int(adaptive)
                match.play(Action.FOLD)
                at = self.app(match)
                at.button[0].click().run()
                self.assertFalse(at.exception)
                d = at.session_state.match.decisions[-1]
                self.assertEqual(d.mode, Mode.ADAPTIVE if adaptive else Mode.RISK)
                panel = markup(at, '<section class="panel strategy"')
                self.assertIn("Expected net chips", panel)
                self.assertIn(d.mode.value, panel)
                self.assertIn('aria-label="AI choice"', panel)
                for move, value in d.values:
                    self.assertIn(move.label, panel)
                    self.assertIn(f"{value:+.2f}", panel)

    def test_split_pot_and_rebuy_controls(self):
        match = Match(deal_seed=3, simulation_seed=4, budget=16)
        match.hand = Hand((8, 8), HUMAN, DealInOrder("2d 3d 4d 5d 6h Ac Kc Qc 7h Jc 8h Tc"))
        check_down(match.hand)
        at = self.app(match)
        self.assertIn("Split pot", markup(at, '<div class="action-heading"'))
        self.assertIn("Each player receives 2 chips", markup(at, '<div class="action-heading"'))
        match.hand = Hand((1, 1), AI, random.Random(25))
        self.assertIn(0, match.hand.stacks)
        at = self.app(match)
        self.assertEqual(at.button[0].label, "Rebuy and deal next hand")
        at.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state.match.number, 2)
        self.assertEqual(sum(at.session_state.match.hand.stacks) + at.session_state.match.hand.pot, 400)
