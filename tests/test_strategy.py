import random
import unittest
from unittest.mock import patch

from poker.engine import AI, BUY_IN, HUMAN, Action, Hand
from poker.equity import Showdown, estimate_showdown
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, BASE_FOLD, SCOUT_HANDS, Mode, Opponent, Wager
from poker.review import explain
from poker.strategy import action_value, decide
from tests.test_engine import DealInOrder, cards, check_down


class EquityTests(unittest.TestCase):
    def test_complete_board_counts_ties_and_all_990_opponent_hands(self):
        royal = cards("As Ks Qs Js Ts")
        ties = estimate_showdown(cards("2d 3h"), royal, random.Random(3), 1000)
        self.assertEqual(ties, Showdown(0, 990, 0, True))
        self.assertEqual((ties.win_probability, ties.equity), (0, 0.5))
        wins = estimate_showdown(cards("As Ks"), cards("Qs Js Ts 3d 7h"), random.Random(8), 1000)
        self.assertEqual(wins, Showdown(990, 0, 0, True))
        limited = estimate_showdown(cards("2d 3h"), royal, random.Random(3), 80)
        self.assertEqual(limited, Showdown(0, 80, 0))

    def test_each_trial_jointly_draws_only_unseen_cards(self):
        class RecordingRandom(random.Random):
            def sample(self, population, k):
                draw = super().sample(population, k)
                draws.append((set(population), draw))
                return draw
        hole, board = cards("As Ks"), cards("2c 3d 4h")
        draws = []
        chance = estimate_showdown(hole, board, RecordingRandom(9), 35)
        self.assertEqual(len(draws), chance.trials)
        for population, draw in draws:
            self.assertTrue(population.isdisjoint(hole + board))
            self.assertEqual(len(population), 47)
            self.assertEqual(len(draw), 4)
            self.assertEqual(len(set(draw)), 4)

    def test_hidden_changes_cannot_change_a_decision(self):
        views = []
        for order in ("As 2h Kh 3s 4d 5d 6d", "As 9d Kh 8c Jc Tc 2d"):
            hand = Hand((200, 200), HUMAN, DealInOrder(order))
            hand.act(Action.CALL)
            views.append(hand.view(AI))
        self.assertEqual(views[0], views[1])
        self.assertFalse(hasattr(views[0], "holes"))
        self.assertFalse(hasattr(views[0], "_deck"))
        a, b = (decide(view, Opponent(), random.Random(6), 100) for view in views)
        self.assertEqual(a, b)


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.hand = Hand((200, 200), HUMAN, random.Random(77))
        self.hand.act(Action.RAISE)
        self.view = self.hand.view(AI)
        self.moves = {m.kind: m for m in self.view.legal}

    def test_expectimax_net_chips_and_legal_action_argmax(self):
        chance = Showdown(40, 20, 40)
        self.assertEqual(self.view.pot, 6)
        expected = {Action.FOLD: 0, Action.CALL: 2, Action.RAISE: 3}
        for kind, expected_value in expected.items():
            self.assertEqual(action_value(self.view, self.moves[kind], chance, 0.25), expected_value)
        self.assertEqual(action_value(self.view, self.moves[Action.RAISE], chance, 1), 6)
        self.assertEqual(action_value(self.view, self.moves[Action.RAISE], Showdown(0, 0, 1), 0), -4)
        opponent = Opponent()
        opponent.begin_hand(SCOUT_HANDS + 1)
        with patch("poker.strategy.estimate_showdown", return_value=chance):
            decision = decide(self.view, opponent, random.Random(3))
        self.assertEqual(tuple(m for m, v in decision.values), self.view.legal)
        self.assertEqual(decision.choice, max(decision.values, key=lambda pair: pair[1])[0])
        self.assertEqual(decision.mode, Mode.RISK)

    def test_probability_thresholds_use_wins_and_choose_only_legal_moves(self):
        opponent = Opponent()
        for wins, ties, want in ((65, 0, Action.RAISE), (40, 0, Action.CALL), (39, 50, Action.FOLD)):
            with patch("poker.strategy.estimate_showdown", return_value=Showdown(wins, ties, 100-wins-ties)):
                d = decide(self.view, opponent, random.Random(2))
                self.assertEqual(d.choice.kind, want)
                self.assertEqual(d.values, ())
        self.hand.act(Action.CALL)
        view = self.hand.view(AI)
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(1, 0, 99)):
            self.assertEqual(decide(view, opponent, random.Random(2)).choice.kind, Action.CHECK)

    def test_review_explains_a_tied_value_and_an_unavailable_raise(self):
        hand = Hand((200, 4), HUMAN, random.Random(77))
        hand.act(Action.RAISE, 4)
        view = hand.view(AI)
        opponent = Opponent()
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(80, 10, 10)):
            decision = decide(view, opponent, random.Random(1))
        self.assertEqual(decision.choice.kind, Action.CALL)
        self.assertIn("no room for a further bet or raise", explain(decision, None)["reason"])
        opponent.begin_hand(SCOUT_HANDS + 1)
        # With 25% equity, calling 2 for a final pot of 8 ties folding at zero.
        with patch("poker.strategy.estimate_showdown", return_value=Showdown(25, 0, 75)):
            decision = decide(view, opponent, random.Random(1))
        analysis = explain(decision, None)
        self.assertEqual(decision.choice.kind, Action.CALL)
        self.assertIn("tied at +0.00", analysis["reason"])
        self.assertIsNone(analysis["opponent"])

    def test_risk_freeze_baseline_and_real_raise_gate(self):
        opponent = Opponent()
        raise_wager = opponent.wager(self.view, self.moves[Action.RAISE])
        bet_wager = Wager(Action.BET, (0.0, 0.4, BASE_FOLD, 0.0))
        self.assertEqual(raise_wager.features, (0.0, 2 / 6, BASE_FOLD, 1.0))
        for _ in range(6):
            opponent.observe(raise_wager, Action.FOLD)
        opponent.observe(raise_wager, Action.RAISE)
        for _ in range(SCOUT_HANDS):
            opponent.begin_hand(_ + 1)
            self.assertEqual(opponent.mode, Mode.PROBABILITY)
        opponent.begin_hand(SCOUT_HANDS + 1)
        self.assertEqual(opponent.mode, Mode.RISK)
        frozen = opponent.fold_probability(raise_wager)
        self.assertGreater(frozen, BASE_FOLD)
        self.assertEqual(opponent.fold_probability(bet_wager), BASE_FOLD)
        for _ in range(20):
            opponent.observe(bet_wager, Action.CALL)
        opponent.begin_hand(SCOUT_HANDS + 2)
        self.assertEqual(opponent.mode, Mode.RISK)
        for _ in range(ADAPTIVE_RAISES - opponent.responses[Action.RAISE]):
            opponent.observe(raise_wager, Action.CALL)
        self.assertEqual(opponent.fold_probability(raise_wager), frozen)
        self.assertEqual(opponent.folds[Action.RAISE], 6)
        self.assertEqual(raise_wager.features[2], BASE_FOLD)
        opponent.begin_hand(SCOUT_HANDS + 3)
        self.assertEqual(opponent.mode, Mode.ADAPTIVE)

    def test_pytorch_learns_context_and_updates_after_new_responses(self):
        opponent = Opponent()
        small = Wager(Action.RAISE, (0.0, 0.12, 0.5, 1.0))
        large = Wager(Action.RAISE, (1.0, 1.8, 0.5, 1.0))
        for _ in range(20):
            opponent.observe(small, Action.CALL)
            opponent.observe(large, Action.FOLD)
        opponent.begin_hand(SCOUT_HANDS + 1)
        self.assertEqual(opponent.mode, Mode.RISK)
        opponent.begin_hand(SCOUT_HANDS + 2)
        low = opponent.fold_probability(small)
        high = opponent.fold_probability(large)
        self.assertLess(low, 0.4)
        self.assertGreater(high, 0.7)
        self.assertEqual(high, opponent.fold_probability(large))
        for _ in range(24):
            opponent.observe(large, Action.RAISE)
        self.assertLess(opponent.fold_probability(large), high - 0.15)


class MatchTests(unittest.TestCase):
    def test_deal_alternates_and_rebuy_keeps_opponent(self):
        match = Match(deal_seed=41, simulation_seed=4, budget=24)
        opponent = match.opponent
        with self.assertRaises(ValueError):
            match.next_hand()
        match.play(Action.FOLD)
        stacks = list(match.hand.stacks)
        match.next_hand()
        self.assertEqual(match.hand.button, AI)
        self.assertEqual(match.number, 2)
        self.assertEqual(sum(match.hand.stacks) + match.hand.pot, sum(stacks))
        match.hand = Hand((1, 2), AI, DealInOrder("2h As 3c Ah 4h Ac 7d 8s 5c 9d 6c Jd"))
        check_down(match.hand)
        self.assertIn(0, match.hand.stacks)
        match.next_hand()
        self.assertEqual(match.hand.stacks, [BUY_IN - 1, BUY_IN - 2])
        self.assertIs(match.opponent, opponent)

    def test_normal_session_progresses_through_all_modes_and_logs_real_replies(self):
        rng = random.Random(1)
        match = Match(deal_seed=18, simulation_seed=33, budget=60)
        reached = set()
        response_counts = {Action.RAISE: 0, Action.BET: 0}
        for _ in range(65):
            reached.add(match.opponent.mode)
            while match.hand.result is None:
                history = match.hand.history
                last = history[-1]
                if last.seat == AI and last.kind in response_counts:
                    response_counts[Action(last.kind)] += 1
                match.play(rng.choice(match.hand.legal_moves()).kind)
            self.assertEqual(sum(match.hand.stacks), 2 * BUY_IN)
            match.next_hand()
        self.assertEqual(reached, set(Mode))
        self.assertEqual(dict(match.opponent.responses), response_counts)
