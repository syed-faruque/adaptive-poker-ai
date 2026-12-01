import unittest
from random import Random

from poker.engine import AI, HUMAN, Action, Hand
from poker.equity import estimate_showdown
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, SCOUT_HANDS, Mode, Opponent, Wager
from poker.ranges import completed_turns
from poker.review import explain
from poker.strategy import decide
from poker.table import _decision
from tests.test_engine import DealInOrder, cards


def river_bet(amount=20, stack=30, holes="8h Qc 7d Jc", board="3h As Kd 8c 4h 5h 9h 2s"):
    hand = Hand((stack, stack), HUMAN, DealInOrder(f"{holes} {board}"))
    hand.act(Action.RAISE, 10)
    hand.act(Action.CALL)
    for _ in range(5):
        hand.act(Action.CHECK)
    hand.act(Action.BET, amount)
    return hand


def enable_adaptive(opponent):
    wager = Wager(Action.RAISE, (0.0, 0.5, 0.35, 1.0))
    for _ in range(ADAPTIVE_RAISES):
        opponent.observe(wager, Action.CALL)
    opponent.begin_hand(SCOUT_HANDS + 2)
    assert opponent.mode == Mode.ADAPTIVE


def decision(hand, opponent):
    return decide(hand.view(AI), opponent, Random(47), 1000)


class BettingRangeTests(unittest.TestCase):
    def test_eights_fold_to_a_pot_bet_in_both_expected_chip_modes(self):
        hand = river_bet()
        opp = Opponent()
        baseline = decision(hand, opp)
        self.assertEqual(baseline.choice.kind, Action.CALL)
        self.assertAlmostEqual(baseline.showdown.equity, (635 + 0.5 * 6) / 990)
        opp.begin_hand(SCOUT_HANDS + 1)
        for mode in (Mode.RISK, Mode.ADAPTIVE):
            if mode == Mode.ADAPTIVE:
                enable_adaptive(opp)
            d = decision(hand, opp)
            review, data = explain(d, None), _decision(d)
            values = {move.kind: value for move, value in d.values}
            self.assertTrue(d.showdown.exact)
            self.assertEqual(d.showdown.trials, 990)
            self.assertEqual(d.choice.kind, Action.FOLD)
            self.assertLess(values[Action.CALL], 0)
            self.assertEqual(values[Action.FOLD], 0)
            self.assertAlmostEqual(review["break_even"], 1 / 3)
            self.assertAlmostEqual(review["uniform_equity"], baseline.showdown.equity)
            self.assertAlmostEqual(review["equity"] * 60 - 20, values[Action.CALL])
            self.assertAlmostEqual(data["win"] + data["tie"] + data["loss"], 1)
            self.assertAlmostEqual(data["win"] + data["tie"] / 2, review["equity"])
            self.assertIn("100% of the pot", review["range_notes"][-1])

    def test_price_card_strength_and_raise_option_can_change_the_move(self):
        opp = Opponent()
        opp.begin_hand(SCOUT_HANDS + 1)
        cheap = decision(river_bet(2, 12), opp)
        strong = decision(river_bet(holes="Ah Qc Ad Jc"), opp)
        deep = decision(river_bet(stack=200), opp)
        self.assertEqual(cheap.choice.kind, Action.CALL)
        self.assertAlmostEqual(explain(cheap, None)["break_even"], 2 / 24)
        self.assertEqual(strong.choice.kind, Action.CALL)
        self.assertIn(Action.RAISE, [m.kind for m, _ in deep.values])
        self.assertEqual(deep.choice.kind, Action.FOLD)

    def test_only_public_cards_at_each_wager_can_affect_the_range(self):
        opp = Opponent()
        opp.begin_hand(SCOUT_HANDS + 1)
        original = decision(river_bet(), opp)
        changed = decision(river_bet(holes="8h Ad 7d Ah"), opp)
        self.assertEqual(changed, original)
        preflop, river = original.range_reads
        self.assertEqual(preflop.turn.board, ())
        self.assertEqual(preflop.turn.fraction, 2)  # Raise increment of 8 into 4 after calling.
        self.assertEqual(river.turn.board, original.view.board)
        hand = Hand((200, 200), HUMAN, Random(42))
        hand.act(Action.RAISE, 10)
        hand.act(Action.RAISE, 20)
        hand.act(Action.RAISE, 30)
        reads = opp.hand_range(hand.view(AI))
        self.assertEqual(len(reads), 1)
        self.assertEqual(reads[0].turn.fraction, preflop.turn.fraction)

    def test_no_voluntary_wager_gives_uniform_equity_and_board_can_still_play(self):
        opp = Opponent()
        hand = Hand((200, 200), HUMAN, Random(1))
        hand.act(Action.CALL)
        uniform = decision(hand, opp)
        opp.begin_hand(SCOUT_HANDS + 1)
        self.assertEqual(decision(hand, opp).showdown, uniform.showdown)
        tied = decision(river_bet(holes="2d Qc 3h Jc", board="4h As Ks Qs 5h Js 7h Ts"), opp)
        self.assertEqual(tied.showdown.tie_probability, 1)
        self.assertEqual(tied.showdown.equity, 0.5)
        self.assertEqual(tied.choice.kind, Action.CALL)

    def test_flop_simulations_weight_the_opposing_cards_before_the_runout(self):
        hand = Hand((100, 100), HUMAN, DealInOrder("8h Qc 7d Jc 3h As Kd 8c"))
        hand.act(Action.RAISE, 10)
        hand.act(Action.CALL)
        hand.act(Action.CHECK)
        hand.act(Action.BET, 20)
        view = hand.view(AI)
        opp = Opponent()
        opp.begin_hand(SCOUT_HANDS + 1)
        # One high-card hand and one set on the flop. Both see the same turn and river.
        deals = iter((cards("Qc Jc 5h 2s"), cards("Ah Ad 5h 2s")))

        class TwoDeals(Random):
            def sample(self, population, k):
                return next(deals)

        chance = estimate_showdown(view.hole, view.board, TwoDeals(), 2, opp.hand_range(view))
        self.assertFalse(chance.exact)
        self.assertEqual((chance.wins, chance.ties, chance.losses), (1, 0, 1))
        self.assertEqual(chance.uniform_equity, 0.5)
        self.assertLess(chance.equity, chance.uniform_equity)

    def test_completed_hands_supply_only_voluntary_actions_and_actually_shown_cards(self):
        match = Match(deal_seed=4, simulation_seed=9, budget=12)
        match.play(Action.FOLD, record_reply=False)
        match.next_hand()
        self.assertFalse(match.opponent.betting_turns)
        match.hand = Hand((200, 200), HUMAN, Random(1))
        match.leave_hand()
        match.next_hand()
        self.assertFalse(match.opponent.betting_turns)
        for action in (Action.FOLD, Action.CALL):
            match.hand = river_bet()
            match.hand.act(action)
            match.next_hand()
            last = match.opponent.betting_turns[-1]
            self.assertEqual(last.turn.fraction, 1)
            self.assertEqual(last.shown_tier, None if action == Action.FOLD else 0)

    def test_adaptive_distinguishes_bluffs_from_value_at_the_same_frequency(self):
        for holes, shown_weak, choice in (("8h Qc 7d Jc", 16, Action.CALL),
                                         ("8h Ah 7d Ad", 0, Action.FOLD)):
            with self.subTest(holes=holes):
                opp = Opponent()
                opp.begin_hand(SCOUT_HANDS + 1)
                before = decision(river_bet(), opp)
                training = river_bet(holes=holes)
                training.act(Action.CALL)
                seen = tuple(completed_turns(training.history, HUMAN, tuple(training.holes[HUMAN])))
                for _ in range(16):
                    opp.betting_turns.extend(seen)
                self.assertEqual(decision(river_bet(), opp), before)  # Frozen scouting profile.
                enable_adaptive(opp)
                after = decision(river_bet(), opp)
                read = after.range_reads[-1]
                self.assertEqual((read.bets, read.opportunities, read.shown, read.shown_weak),
                                 (16, 16, 16, shown_weak))
                self.assertEqual(after.choice.kind, choice)
                self.assertEqual(before.range_reads[-1].shown, 0)

    def test_repeated_large_bets_widen_the_range_even_when_the_bettor_mucks(self):
        opp = Opponent()
        opp.begin_hand(SCOUT_HANDS + 1)
        enable_adaptive(opp)
        before = decision(river_bet(), opp)
        prior = river_bet()
        prior.act(Action.FOLD)
        for _ in range(16):
            opp.betting_turns.extend(completed_turns(prior.history, HUMAN, None))
        after = decision(river_bet(), opp)
        self.assertEqual(after.range_reads[-1].shown, 0)
        self.assertGreater(after.showdown.equity, before.showdown.equity)
        self.assertEqual(after.choice.kind, Action.CALL)
