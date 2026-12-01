import random
import unittest
from itertools import combinations

from poker.cards import RANKS, describe_rank, hand_rank
from poker.engine import AI, HUMAN, Action, Hand, Street


def cards(text):
    return tuple("cdhs".index(card[1]) * 13 + RANKS.index(card[0]) for card in text.split())


class DealInOrder(random.Random):
    def __init__(self, order):
        super().__init__(0)
        self.order = cards(order)

    def shuffle(self, deck):
        deck[:] = [c for c in deck if c not in self.order] + list(reversed(self.order))


def check_down(hand):
    while hand.result is None:
        kinds = {m.kind for m in hand.legal_moves()}
        hand.act(Action.CHECK if Action.CHECK in kinds else Action.CALL)


class CardTests(unittest.TestCase):
    def test_categories_and_kickers(self):
        hands = [
            "As Kd 9s 7h 5s 3h 2d", "As Ad 9s 7h 5s 3h 2d",
            "As Ad 9s 9h 5s 3h 2d", "As Ad Ah 7h 5s 3h 2d",
            "As 2d 3s 4h 5s 9h Td", "As 9s 7s 6s 3s 2h Ad",
            "As Ah Ad Ks Kh Kd 2c", "As Ah Ad Ac Ks Kh 2c",
            "As 2s 3s 4s 5s 9d Td",
        ]
        scores = [hand_rank(cards(h)) for h in hands]
        self.assertEqual([s[0] for s in scores], list(range(9)))
        self.assertEqual(scores, sorted(scores))
        self.assertEqual(scores[4], (4, 5))
        self.assertEqual(scores[6], (6, 14, 13))
        self.assertEqual(scores[7], (7, 14, 13))
        self.assertEqual(scores[8], (8, 5))
        self.assertEqual(hand_rank(cards("Ah Ad Kh Kd Qc Qd 2s")), (2, 14, 13, 12))
        self.assertEqual(describe_rank(hand_rank(cards("As Ks Qs Js Ts"))), "Royal flush")

    def test_best_of_seven_matches_all_five_card_subsets(self):
        rng = random.Random(2831)
        for _ in range(350):
            hand = rng.sample(range(52), 7)
            self.assertEqual(hand_rank(hand), max(hand_rank(five) for five in combinations(hand, 5)))


class EngineTests(unittest.TestCase):
    def test_blinds_option_position_bet_and_raise_sizes(self):
        hand = Hand((200, 200), HUMAN, random.Random(1))
        self.assertEqual((hand.stacks, hand.bets, hand.pot, hand.turn), ([199, 198], [1, 2], 3, HUMAN))
        self.assertEqual([m.label for m in hand.legal_moves()], ["Fold", "Call 1", "Raise to 4"])
        before = hand.view(HUMAN)
        with self.assertRaises(ValueError):
            hand.act(Action.CHECK)
        self.assertEqual(before, hand.view(HUMAN))
        hand.act(Action.CALL)
        self.assertEqual([m.label for m in hand.legal_moves()], ["Check", "Raise to 4"])
        hand.act(Action.CHECK)
        self.assertEqual((hand.street, hand.turn, len(hand.board)), (Street.FLOP, AI, 3))
        self.assertEqual([m.label for m in hand.legal_moves()], ["Check", "Bet 2"])
        hand.act(Action.CHECK)
        hand.act(Action.BET)
        hand.act(Action.RAISE)
        self.assertEqual([m.label for m in hand.legal_moves()], ["Fold", "Call 2", "Raise to 6"])
        hand.act(Action.CALL)
        self.assertEqual((hand.street, hand.turn, hand.pot), (Street.TURN, AI, 12))
        self.assertEqual([m.label for m in hand.legal_moves()], ["Check", "Bet 4"])
        hand.act(Action.BET)
        self.assertEqual([m.label for m in hand.legal_moves()], ["Fold", "Call 4", "Raise to 8"])

    def test_fold_payout_is_single_and_hands_stay_hidden(self):
        hand = Hand((200, 200), HUMAN, random.Random(1))
        hand.act(Action.FOLD)
        self.assertIsNone(hand.result.ranks)
        self.assertEqual(hand.result.payouts, (0, 3))
        self.assertEqual(hand.stacks, [199, 201])
        self.assertEqual(hand.pot, 0)
        self.assertIsNone(hand.turn)
        with self.assertRaises(ValueError):
            hand.act(Action.FOLD)
        self.assertEqual(hand.stacks, [199, 201])

    def test_custom_raise_increments_pot_presets_and_new_street(self):
        hand = Hand((200, 200), HUMAN, random.Random(11))
        hand.act(Action.RAISE, 10)
        limits = hand.wager_range()
        self.assertEqual((limits.minimum, limits.maximum, limits.pot_after_call), (18, 200, 20))
        self.assertEqual([limits.pot_fraction(a, b) for a, b in [(1, 2), (3, 4), (1, 1)]], [20, 25, 30])
        hand.act(Action.RAISE, 35)
        self.assertEqual(hand.wager_range().minimum, 60)
        self.assertEqual((hand.history[-1].cost, hand.history[-1].total), (33, 35))
        hand.act(Action.CALL)
        self.assertEqual((hand.street, hand.pot, hand.wager_range().minimum), (Street.FLOP, 70, 2))
        hand.act(Action.BET, 13)
        self.assertEqual(hand.wager_range().minimum, 26)

    def test_invalid_sizes_leave_every_chip_and_action_unchanged(self):
        hand = Hand((200, 187), HUMAN, random.Random(11))
        before = hand.view(HUMAN)
        for kind, total in [(Action.RAISE, v) for v in (0, 3, 188, 999, 5.5, True, "4")] + [(Action.CALL, 2)]:
            with self.subTest(kind=kind, total=total), self.assertRaises(ValueError):
                hand.act(kind, total)
            self.assertEqual(hand.view(HUMAN), before)

    def test_only_short_all_in_and_effective_stack_cap(self):
        hand = Hand((200, 39), HUMAN, random.Random(11))
        hand.act(Action.RAISE, 26)
        limits = hand.wager_range()
        self.assertEqual((limits.minimum, limits.maximum, limits.pot_fraction(1, 1)), (39, 39, 39))
        hand.act(Action.RAISE, 39)
        self.assertIsNone(hand.wager_range())
        hand.act(Action.CALL)
        self.assertEqual((hand.result.pot, len(hand.board), sum(hand.stacks)), (78, 5, 239))

    def test_short_raise_and_blind_all_ins(self):
        hand = Hand((9, 5), HUMAN, random.Random(10))
        hand.act(Action.RAISE)
        self.assertEqual(hand.legal_moves()[-1].label, "Raise to 5")
        hand.act(Action.RAISE)
        self.assertEqual([m.label for m in hand.legal_moves()], ["Fold", "Call 1"])
        hand.act(Action.CALL)
        self.assertEqual((hand.result.pot, len(hand.board), sum(hand.stacks)), (10, 5, 14))
        for stacks in ((1, 100), (100, 1), (1, 1)):
            hand = Hand(stacks, AI, random.Random(12))
            self.assertEqual((hand.result.pot, len(hand.board), sum(hand.stacks)), (2, 5, sum(stacks)))
        hand = Hand((100, 2), HUMAN, random.Random(2))
        self.assertEqual([m.label for m in hand.legal_moves()], ["Fold", "Call 1"])
        hand.act(Action.FOLD)
        self.assertEqual(hand.stacks, [99, 3])

    def test_board_plays_and_split_is_paid(self):
        deal = DealInOrder("2d 3d 4d 5d 6h Ac Kc Qc 7h Jc 8h Tc")
        hand = Hand((20, 20), HUMAN, deal)
        check_down(hand)
        self.assertEqual(hand.board, list(cards("Ac Kc Qc Jc Tc")))
        self.assertEqual(hand.result.winners, (HUMAN, AI))
        self.assertEqual(hand.result.payouts, (2, 2))
        self.assertEqual(hand.stacks, [20, 20])

    def test_random_play_conserves_chips_and_offers_only_payable_moves(self):
        rng = random.Random(78)
        seen = set()
        for _ in range(800):
            stacks = (rng.randint(1, 60), rng.randint(1, 60))
            hand = Hand(stacks, rng.randrange(2), rng)
            while hand.result is None:
                self.assertEqual(sum(hand.stacks) + hand.pot, sum(stacks))
                known = hand.holes[0] + hand.holes[1] + hand.board
                self.assertEqual(len(set(known)), len(known))
                moves = hand.legal_moves()
                self.assertLessEqual(len(moves), 3)
                self.assertLessEqual(sum(m.aggressive for m in moves), 1)
                self.assertTrue(all(0 <= m.cost <= hand.stacks[hand.turn] for m in moves))
                move = rng.choice(moves)
                seen.add(move.kind)
                if move.aggressive:
                    limits = hand.wager_range()
                    hand.act(move.kind, rng.randint(limits.minimum, limits.maximum))
                else:
                    hand.act(move.kind)
            self.assertEqual(sum(hand.stacks), sum(stacks))
            self.assertEqual(sum(hand.result.payouts), hand.result.pot)
            self.assertEqual(hand.legal_moves(), ())
        self.assertEqual(seen, set(Action))
