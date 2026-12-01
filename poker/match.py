"""Coordinate the real table, the AI's restricted view, and observed human replies."""

from random import Random, SystemRandom

from .engine import AI, BUY_IN, HUMAN, Action, Hand
from .opponent import Opponent, Wager
from .ranges import completed_turns
from .strategy import DEFAULT_BUDGET, Decision, decide


class Match:
    def __init__(self, *, deal_seed: int | None = None, simulation_seed: int | None = None,
                 budget: int = DEFAULT_BUDGET):
        self._deal_rng = SystemRandom() if deal_seed is None else Random(deal_seed)
        self._simulation_rng = Random(simulation_seed)
        self.budget = budget
        self.opponent = Opponent()
        self.number = 0
        self.hand: Hand
        self.decisions: list[Decision] = []
        self._awaiting_reply: Wager | None = None
        self._deal((BUY_IN, BUY_IN), HUMAN)

    def _deal(self, stacks: tuple[int, int], button: int) -> None:
        self.number += 1
        self.opponent.begin_hand(self.number)
        self.hand = Hand(stacks, button, self._deal_rng)
        self.decisions = []
        self.decision_replies: dict[int, Action] = {}
        self._awaiting_reply = None
        self._play_ai()

    def next_hand(self) -> None:
        if self.hand.result is None:
            raise ValueError("Finish the current hand before dealing another.")
        shown = tuple(self.hand.holes[HUMAN]) if self.hand.result.ranks is not None else None
        self.opponent.betting_turns.extend(completed_turns(self.hand.history, HUMAN, shown))
        stacks = (self.hand.stacks[HUMAN], self.hand.stacks[AI])
        if min(stacks) == 0:
            stacks = (BUY_IN, BUY_IN)
        self._deal(stacks, 1 - self.hand.button)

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
