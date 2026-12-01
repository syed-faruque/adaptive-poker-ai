import json
import random
import unittest
from pathlib import Path

from streamlit.components.v2.bidi_component.main import _make_trigger_id
from streamlit.proto.WidgetStates_pb2 import WidgetStates
from streamlit.testing.v1 import AppTest

from poker.engine import AI, HUMAN, Action, Hand
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, SCOUT_HANDS, Mode, Wager
from poker.table import TableSession
from tests.test_engine import DealInOrder, check_down

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def view(app):
    return json.loads(app.get("bidi_component")[0].proto.json)


class InterfaceTests(unittest.TestCase):
    def app(self, match=None):
        app = AppTest.from_file(APP, default_timeout=25)
        if match is not None:
            app.session_state["table"] = TableSession(match)
        app.run()
        self.assertFalse(app.exception)
        return app

    def click(self, app, op, **kwargs):
        # Streamlit's AppTest currently exposes v2 components as raw widgets.
        proto = app.get("bidi_component")[0].proto
        command = {"op": op, "revision": view(app)["revision"], **kwargs}
        state = WidgetStates()
        state.widgets.add(id=_make_trigger_id(proto.id, "events"),
                          json_trigger_value=json.dumps([{"event": "command", "value": command}]))
        app._run(state)
        self.assertFalse(app.exception)
        return view(app)

    def test_folding_and_dealing_again_via_component(self):
        app = self.app()
        first = view(app)
        self.assertEqual(first["actions"], {"fold": 0, "call": 1, "raise": 3})
        self.assertEqual(first["sizing"], {"min": 4, "max": 200, "half": 4, "three_quarters": 5, "pot": 6})
        self.assertEqual(first["progress"], "Scouting hand 1 of 12")
        self.assertEqual(first["seats"][AI]["cards"], [])
        folded = self.click(app, "act", kind="fold")
        self.assertEqual(folded["summary"], "Poker AI wins 3 chips")
        self.assertFalse(folded["showdown"])
        self.assertEqual(len(folded["seats"][AI]["cards"]), 2)
        self.assertEqual(folded["review"]["cards"], folded["seats"][AI]["cards"])
        self.assertEqual(folded["decisions"], [])
        # Retransmission of the old click must not advance or settle twice.
        self.assertEqual(self.click(app, "act", kind="fold", revision=0)["revision"], folded["revision"])
        next_hand = self.click(app, "next")
        self.assertEqual(next_hand["number"], 2)
        self.assertTrue(next_hand["seats"][AI]["dealer"])
        self.assertEqual(next_hand["ledger"][0]["net"], -1)
        self.assertEqual(next_hand["ledger"][0]["review"], folded["review"])

    def test_check_call_to_showdown_shows_cards_and_odds(self):
        app = self.app(Match(deal_seed=3, simulation_seed=4, budget=32))
        data = self.click(app, "act", kind="call")
        self.assertTrue(data["decisions"])
        for _ in range(12):
            if data["finished"]:
                break
            data = self.click(app, "act", kind="check" if "check" in data["actions"] else "call")
        self.assertTrue(data["showdown"])
        self.assertTrue(all("analysis" in d for d in data["decisions"]))
        self.assertEqual(len(data["seats"][AI]["cards"]), 2)
        self.assertEqual(len(data["board"]), 5)
        self.assertEqual(data["actions"], {})

    def test_custom_raise_component_callback(self):
        app = self.app(Match(deal_seed=9, simulation_seed=4, budget=32))
        self.assertEqual(self.click(app, "act", kind="raise", total=2)["revision"], 0)
        data = self.click(app, "act", kind="raise", total=17)
        self.assertEqual(data["revision"], 1)
        self.assertIn("You · Raise to 17", [e["text"] for e in data["history"]])

    def test_demo_bookmark_and_switch_through_component(self):
        app = AppTest.from_file(APP, default_timeout=25)
        app.query_params["demo"] = "frequent-bluffer"
        app.run()
        self.assertFalse(app.exception)
        loaded = view(app)
        self.assertEqual(loaded["demo"]["key"], "frequent-bluffer")
        called = self.click(app, "act", kind="bet", total=loaded["demo"]["bluff"])
        self.assertEqual(called["decisions"][-1]["choice"], "Call 20")
        self.assertEqual(called["decisions"][-1]["analysis"]["similar_showdowns"], {"weak": 5, "total": 6})
        opponent = app.session_state.table.match.opponent
        continued = self.click(app, "next")
        self.assertIs(app.session_state.table.match.opponent, opponent)
        self.assertEqual(app.session_state.table.match.hand.starting_stacks, (200, 200))
        self.assertEqual((continued["number"], continued["mode"], continued["phase"]), (66, Mode.ADAPTIVE, "Preflop"))
        self.assertEqual(continued["ledger"][-1]["review"], called["review"])
        self.assertFalse(continued["demo"]["checkpoint"])
        early = self.click(app, "load_demo", key="before-bluffs")
        self.assertEqual(early["board"], loaded["board"])
        folded = self.click(app, "act", kind="bet", total=20)
        self.assertEqual(folded["decisions"][-1]["choice"], "Fold")
        self.assertEqual(folded["decisions"][-1]["analysis"]["similar_showdowns"], {"weak": 0, "total": 1})
        continued = self.click(app, "next")
        self.assertEqual(continued["number"], 14)
        self.assertEqual(app.session_state.table.match.hand.starting_stacks, tuple(s["stack"] for s in folded["seats"]))
        restored = self.click(app, "return_game")
        self.assertEqual((restored["demo"], restored["number"]), (None, 1))

    def test_frequent_folder_replay_responses_and_continuation(self):
        app = AppTest.from_file(APP, default_timeout=25)
        app.query_params["demo"] = "frequent-folder"
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(len(view(app)["demo_options"]), 3)
        for reply, winner in (("fold", AI), ("call", HUMAN)):
            with self.subTest(reply=reply):
                start = view(app)
                self.assertEqual(start["demo"]["suggested_action"], "check")
                self.assertIsNone(start["demo"]["bluff"])
                self.assertFalse(start["clock"]["enabled"])
                facing = self.click(app, "act", kind="check")
                self.assertEqual(facing["decisions"][-1]["choice"], "Bet 4")
                self.assertEqual(facing["actions"]["call"], 4)
                self.assertFalse(facing["seats"][AI]["cards"])
                self.assertIsNone(facing["review"])
                end = self.click(app, "act", kind=reply)
                self.assertTrue(end["seats"][winner]["winner"])
                self.assertEqual(len(end["review"]["cards"]), 2)
                prediction = end["decisions"][0]["analysis"]["opponent"]
                self.assertEqual((prediction["street_folds"], prediction["street_replies"]), (6, 8))
                self.assertLess(prediction["scouting"]["value"], 0)
                self.assertEqual(end["review"]["replies"], 1)
                if reply == "fold":
                    self.click(app, "load_demo", key="frequent-folder")
        following = self.click(app, "next")
        self.assertEqual((following["number"], following["mode"], following["demo"]["checkpoint"]),
                         (58, Mode.ADAPTIVE, False))
        self.assertEqual(following["ledger"][-1]["review"], end["review"])
        self.assertEqual(self.click(app, "return_game")["number"], 1)

    def test_risk_and_adaptive_display_every_legal_value_and_choice(self):
        for adaptive in (False, True):
            with self.subTest(adaptive=adaptive):
                match = Match(deal_seed=9, simulation_seed=2, budget=48)
                if adaptive:
                    wager = Wager(Action.RAISE, (0, 0.4, 0.35, 1))
                    for i in range(ADAPTIVE_RAISES):
                        match.opponent.observe(wager, Action.CALL if i % 2 else Action.FOLD)
                match.number = SCOUT_HANDS + int(adaptive)
                match.play(Action.FOLD)
                app = self.app(match)
                data = self.click(app, "next")
                decision = app.session_state.table.match.decisions[-1]
                self.assertEqual(data["mode"], Mode.ADAPTIVE if adaptive else Mode.RISK)
                expected = [{"label": m.label, "value": v, "chosen": m == decision.choice} for m, v in decision.values]
                self.assertEqual(data["decisions"][-1]["values"], expected)

    def test_split_pot_and_rebuy_controls(self):
        match = Match(deal_seed=3, simulation_seed=4, budget=16)
        match.hand = Hand((8, 8), HUMAN, DealInOrder("2d 3d 4d 5d 6h Ac Kc Qc 7h Jc 8h Tc"))
        check_down(match.hand)
        data = view(self.app(match))
        self.assertIn("Split pot", data["summary"])
        self.assertEqual(data["outcome_detail"], "Each player receives 2 chips.")
        match.hand = Hand((1, 1), AI, random.Random(25))
        app = self.app(match)
        self.assertTrue(view(app)["rebuy"])
        second = self.click(app, "next")
        self.assertEqual(second["number"], 2)
        self.assertEqual(sum(s["stack"] for s in second["seats"]) + second["pot"], 400)
