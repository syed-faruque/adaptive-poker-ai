"""Record public responses and keep scouting, frozen, and adaptive estimates distinct."""

from collections import Counter, deque
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from .engine import Action, Move, View
from .ranges import PastTurn, RangeRead, read_range

if TYPE_CHECKING:
    from .fold_model import FoldModel

SCOUT_HANDS = 12
MIN_SCOUT_RESPONSES = 4
ADAPTIVE_RAISES = 16
BASE_FOLD = 0.35
PRIOR_WEIGHT = 4
MODEL_WINDOW = 256


class Mode(StrEnum):
    PROBABILITY = "Probability"
    RISK = "Risk/reward"
    ADAPTIVE = "Adaptive"


@dataclass(frozen=True)
class Wager:
    kind: Action
    features: tuple[float, ...]


@dataclass(frozen=True)
class FoldEstimate:
    wager: Wager
    probability: float
    observations: int  # Frozen replies of this kind, or examples in the fitted model window.
    scouting_probability: float | None = None
    street_folds: int = 0
    street_replies: int = 0


@dataclass(frozen=True)
class Observation:
    wager: Wager
    folded: bool


class Opponent:
    def __init__(self):
        self.mode = Mode.PROBABILITY
        self.responses: Counter[Action] = Counter()
        self.folds: Counter[Action] = Counter()
        self.samples: deque[Observation] = deque(maxlen=MODEL_WINDOW)
        self.frozen: dict[Action, float] = {}
        self.scouting_replies: dict[Action, int] = {}
        self.betting_turns: deque[PastTurn] = deque(maxlen=MODEL_WINDOW)
        self.scouting_turns: tuple[PastTurn, ...] = ()
        self._model: FoldModel | None = None
        self._trained_count = -1

    def fold_rate(self, kind: Action) -> float:
        return (self.folds[kind] + PRIOR_WEIGHT * BASE_FOLD) / (self.responses[kind] + PRIOR_WEIGHT)

    def begin_hand(self, number: int) -> None:
        if number <= SCOUT_HANDS:
            return
        if not self.frozen:
            self.scouting_turns = tuple(self.betting_turns)
            for kind in (Action.BET, Action.RAISE):
                self.scouting_replies[kind] = self.responses[kind]
                self.frozen[kind] = (self.fold_rate(kind)
                                     if self.responses[kind] >= MIN_SCOUT_RESPONSES else BASE_FOLD)
        self.mode = Mode.RISK
        if number > SCOUT_HANDS + 1 and self.responses[Action.RAISE] >= ADAPTIVE_RAISES:
            self.mode = Mode.ADAPTIVE

    def hand_range(self, view: View) -> tuple[RangeRead, ...]:
        past = self.betting_turns if self.mode == Mode.ADAPTIVE else self.scouting_turns
        return read_range(view.history, 1 - view.seat, past)

    def wager(self, view: View, move: Move) -> Wager:
        if not move.aggressive:
            raise ValueError("A fold prediction needs a bet or raise.")
        price = move.total - view.bets[1 - view.seat]
        features = (view.street / 3, min(2.0, price / max(1, view.pot)),
                    self.fold_rate(move.kind), float(move.kind == Action.RAISE))
        return Wager(move.kind, features)

    def observe(self, wager: Wager, reply: Action) -> None:
        if reply not in (Action.FOLD, Action.CALL, Action.RAISE):
            raise ValueError("A wager must be folded to, called, or raised.")
        folded = reply == Action.FOLD
        self.samples.append(Observation(wager, folded))
        self.responses[wager.kind] += 1
        self.folds[wager.kind] += int(folded)

    def estimate_fold(self, wager: Wager) -> FoldEstimate:
        if self.mode == Mode.ADAPTIVE:
            if self._model is None:
                from .fold_model import FoldModel
                self._model = FoldModel()
            count = self.responses.total()
            if self._trained_count != count:
                self._model.fit(self.samples)
                self._trained_count = count
            same_street = [s.folded for s in self.samples if s.wager.kind == wager.kind
                           and s.wager.features[0] == wager.features[0]]
            return FoldEstimate(wager, self._model.predict(wager.features), len(self.samples),
                                scouting_probability=self.frozen.get(wager.kind, BASE_FOLD),
                                street_folds=sum(same_street), street_replies=len(same_street))
        return FoldEstimate(wager, self.frozen.get(wager.kind, BASE_FOLD),
                            self.scouting_replies.get(wager.kind, 0))

    def fold_probability(self, wager: Wager) -> float:
        return self.estimate_fold(wager).probability
