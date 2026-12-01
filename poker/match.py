"""Coordinate the real table, the AI's restricted view, and observed human replies."""

from random import Random, SystemRandom

from .engine import AI, BUY_IN, HUMAN, Action, Hand
from .opponent import Opponent, Wager
from .ranges import completed_turns
from .strategy import DEFAULT_BUDGET, Decision, decide


def finish_hand(hand: Hand, opponent: Opponent) -> tuple[int, int]:
    """Record the public evidence from a completed hand and carry the stacks forward."""
    if hand.result is None:
        raise ValueError("Finish the current hand before dealing another.")
    shown = tuple(hand.holes[HUMAN]) if hand.result.ranks is not None else None
    opponent.betting_turns.extend(completed_turns(hand.history, HUMAN, shown))
    if min(hand.stacks) == 0:
        return (BUY_IN, BUY_IN)
    return hand.stacks[HUMAN], hand.stacks[AI]


class Match:
    def __init__(self, *, deal_seed: int | None = None, simulation_seed: int | None = None,
                 budget: int = DEFAULT_BUDGET, opening_hand: Hand | None = None,
                 opponent: Opponent | None = None, completed_hands: int = 0):
        self._deal_rng = SystemRandom() if deal_seed is None else Random(deal_seed)
        self._simulation_rng = Random(simulation_seed)
        self.budget = budget
        self.opponent = Opponent() if opponent is None else opponent
        self.number = completed_hands
        hand = opening_hand if opening_hand is not None else Hand((BUY_IN, BUY_IN), HUMAN, self._deal_rng)
        self._start_hand(hand)

    def _start_hand(self, hand: Hand) -> None:
        self.number += 1
        self.opponent.begin_hand(self.number)
        self.hand = hand
        self.decisions: list[Decision] = []
        self.decision_replies: dict[int, Action] = {}
        self._awaiting_reply: Wager | None = None
        self._play_ai()

    def next_hand(self) -> None:
        stacks = finish_hand(self.hand, self.opponent)
        self._start_hand(Hand(stacks, 1 - self.hand.button, self._deal_rng))

    def play(self, kind: Action, total: int | None = None, *, record_reply: bool = True) -> None:
        if self.hand.turn != HUMAN:
            raise ValueError("It is not your turn.")
        self.hand.act(kind, total, voluntary=record_reply)
        if self._awaiting_reply is not None:
            if record_reply:
                self.opponent.observe(self._awaiting_reply, kind)
                self.decision_replies[len(self.decisions) - 1] = kind
            self._awaiting_reply = None
        self._play_ai()

    def leave_hand(self) -> None:
        if self.hand.result is None:
            self.hand.forfeit(HUMAN)
        self._awaiting_reply = None

    def _play_ai(self) -> None:
        while self.hand.turn == AI:
            view = self.hand.view(AI)
            decision = decide(view, self.opponent, self._simulation_rng, self.budget)
            self.hand.act(decision.choice.kind)
            self.decisions.append(decision)
            if decision.choice.aggressive:
                self._awaiting_reply = self.opponent.wager(view, decision.choice)
