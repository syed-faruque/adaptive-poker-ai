"""A two-seat, fixed-limit Hold'em state machine."""

from dataclasses import dataclass
from enum import IntEnum, StrEnum
from random import Random

from .cards import DECK, Rank, hand_rank

HUMAN, AI = 0, 1
SMALL_BLIND, BIG_BLIND = 1, 2
BUY_IN = 200


class Street(IntEnum):
    PREFLOP = 0
    FLOP = 1
    TURN = 2
    RIVER = 3

    @property
    def label(self) -> str:
        return ("Preflop", "Flop", "Turn", "River")[self]


class Action(StrEnum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"


@dataclass(frozen=True)
class Move:
    kind: Action
    cost: int       # Additional chips paid on this action
    total: int      # Player's total contribution on this street after acting

    @property
    def aggressive(self) -> bool:
        return self.kind in (Action.BET, Action.RAISE)

    @property
    def label(self) -> str:
        if self.kind == Action.RAISE:
            return f"Raise to {self.total}"
        if self.kind in (Action.CALL, Action.BET):
            return f"{self.kind.value.title()} {self.cost}"
        return self.kind.value.title()


@dataclass(frozen=True)
class Event:
    street: Street
    seat: int | None
    kind: str
    cost: int = 0
    total: int = 0
    cards: tuple[int, ...] = ()


@dataclass(frozen=True)
class View:
    seat: int
    hole: tuple[int, ...]
    board: tuple[int, ...]
    button: int
    street: Street
    pot: int
    stacks: tuple[int, ...]
    bets: tuple[int, ...]
    turn: int | None
    history: tuple[Event, ...]
    legal: tuple[Move, ...]


@dataclass(frozen=True)
class Result:
    pot: int
    winners: tuple[int, ...]
    payouts: tuple[int, int]
    ranks: tuple[Rank, Rank] | None   # Available only at showdown


class Hand:
    def __init__(self, stacks: tuple[int, int], button: int, rng: Random):
        if len(stacks) != 2 or min(stacks) < 1 or button not in (HUMAN, AI):
            raise ValueError("A hand needs two funded seats and a valid button.")
        self.button = button
        self.stacks = list(stacks)
        self.bets = [0, 0]
        self.pot = 0
        self.street = Street.PREFLOP
        self.board: list[int] = []
        self.history: list[Event] = []
        self.result: Result | None = None
        self._deck = list(DECK)
        rng.shuffle(self._deck)
        self.holes: list[list[int]] = [[], []]
        for seat in (1 - button, button) * 2:
            self.holes[seat].append(self._deck.pop())

        # Effective stacks cap every wager, including a blind against a short stack.
        effective = min(stacks)
        for seat, blind, kind in ((button, SMALL_BLIND, "small blind"),
                                  (1 - button, BIG_BLIND, "big blind")):
            cost = min(blind, effective)
            self._pay(seat, cost)
            self.history.append(Event(self.street, seat, kind, cost, cost))
        self._pending = {s for s in (HUMAN, AI) if self.stacks[s]}
        self.turn: int | None = button
        if min(self.stacks) == 0 and self.bets[0] == self.bets[1]:
            self._end_round()

    def _pay(self, seat: int, amount: int) -> None:
        self.stacks[seat] -= amount
        self.bets[seat] += amount
        self.pot += amount

    def legal_moves(self) -> tuple[Move, ...]:
        if self.turn is None:
            return ()
        seat = self.turn
        paid = self.bets[seat]
        highest = max(self.bets)
        owed = highest - paid
        if owed:
            moves = [Move(Action.FOLD, 0, paid), Move(Action.CALL, owed, highest)]
        else:
            moves = [Move(Action.CHECK, 0, paid)]
        increment = BIG_BLIND if self.street <= Street.FLOP else 2 * BIG_BLIND
        limit = min(bet + stack for bet, stack in zip(self.bets, self.stacks))
        target = min(highest + increment, limit)
        if target > highest:
            kind = Action.RAISE if highest else Action.BET
            moves.append(Move(kind, target - paid, target))
        return tuple(moves)

    def view(self, seat: int) -> View:
        return View(seat, tuple(self.holes[seat]), tuple(self.board), self.button,
                    self.street, self.pot, tuple(self.stacks), tuple(self.bets),
                    self.turn, tuple(self.history), self.legal_moves() if self.turn == seat else ())

    def act(self, kind: Action) -> None:
        move = next((m for m in self.legal_moves() if m.kind == kind), None)
        if move is None or self.turn is None:
            raise ValueError(f"Illegal action: {kind}")
        seat, other = self.turn, 1 - self.turn
        self.history.append(Event(self.street, seat, move.kind.value, move.cost, move.total))
        if kind == Action.FOLD:
            self._settle((other,), None)
            return
        self._pay(seat, move.cost)
        self._pending.discard(seat)
        if move.aggressive:
            self._pending = {other}
        matched_all_in = min(self.stacks) == 0 and self.bets[0] == self.bets[1]
        if matched_all_in or not self._pending:
            self._end_round()
        else:
            self.turn = other

    def _end_round(self) -> None:
        while self.street < Street.RIVER:
            self.street = Street(self.street + 1)
            self._deck.pop()  # Burn before each community deal.
            count = 3 if self.street == Street.FLOP else 1
            cards = tuple(self._deck.pop() for _ in range(count))
            self.board.extend(cards)
            self.history.append(Event(self.street, None, "deal", cards=cards))
            self.bets = [0, 0]
            if min(self.stacks) > 0:
                self._pending = {HUMAN, AI}
                self.turn = 1 - self.button
                return
        ranks = (hand_rank(self.holes[0] + self.board), hand_rank(self.holes[1] + self.board))
        best = max(ranks)
        self._settle(tuple(s for s in (HUMAN, AI) if ranks[s] == best), ranks)

    def _settle(self, winners: tuple[int, ...], ranks: tuple[Rank, Rank] | None) -> None:
        share, odd = divmod(self.pot, len(winners))
        payouts = [share if s in winners else 0 for s in (HUMAN, AI)]
        if odd:
            payouts[1 - self.button] += odd
        self.result = Result(self.pot, winners, (payouts[0], payouts[1]), ranks)
        for seat in (HUMAN, AI):
            self.stacks[seat] += payouts[seat]
        self.pot = 0
        self.bets = [0, 0]
        self.turn = None
        self._pending.clear()
