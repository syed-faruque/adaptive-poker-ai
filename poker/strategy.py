"""Probability thresholds and a depth-limited expectimax policy."""

from dataclasses import dataclass
from random import Random

from .engine import Action, Move, Street, View
from .equity import Showdown, estimate_showdown
from .opponent import FoldEstimate, Mode, Opponent
from .ranges import RangeRead

DEFAULT_BUDGET = 1000
ATTACK_AT = 0.65
CALL_AT = 0.40


@dataclass(frozen=True)
class Decision:
    mode: Mode
    view: View
    choice: Move
    showdown: Showdown
    values: tuple[tuple[Move, float], ...] = ()
    fold_estimate: FoldEstimate | None = None
    range_reads: tuple[RangeRead, ...] = ()

    @property
    def street(self) -> Street:
        return self.view.street

    @property
    def fold_probability(self) -> float | None:
        return self.fold_estimate.probability if self.fold_estimate is not None else None


def action_value(view: View, move: Move, chance: Showdown, fold_probability: float) -> float:
    """Expected stack change measured from the instant before this decision."""
    if move.kind == Action.FOLD:
        return 0.0
    if not move.aggressive:
        return chance.net_chips(view.pot + move.cost, move.cost)
    # Opponent chance node. A fold wins the current pot. A call buys a showdown.
    opponent_call = move.total - view.bets[1 - view.seat]
    called_pot = view.pot + move.cost + opponent_call
    called_value = chance.net_chips(called_pot, move.cost)
    return fold_probability * view.pot + (1 - fold_probability) * called_value


def decide(view: View, opponent: Opponent, rng: Random, budget: int = DEFAULT_BUDGET) -> Decision:
    if view.turn != view.seat or not view.legal:
        raise ValueError("A decision needs the acting seat's view.")
    reads = () if opponent.mode == Mode.PROBABILITY else opponent.hand_range(view)
    chance = estimate_showdown(view.hole, view.board, rng, budget, reads)
    moves = {move.kind: move for move in view.legal}
    aggression = next((move for move in view.legal if move.aggressive), None)
    if opponent.mode == Mode.PROBABILITY:
        if aggression and chance.win_probability >= ATTACK_AT:
            choice = aggression
        elif Action.CHECK in moves:
            choice = moves[Action.CHECK]
        elif chance.win_probability >= CALL_AT:
            choice = moves[Action.CALL]
        else:
            choice = moves[Action.FOLD]
        return Decision(opponent.mode, view, choice, chance)

    estimate = opponent.estimate_fold(opponent.wager(view, aggression)) if aggression else None
    p_fold = estimate.probability if estimate is not None else 0.0
    values = tuple((m, action_value(view, m, chance, p_fold)) for m in view.legal)
    # An exact tie favors seeing the cards for the lowest additional commitment.
    choice, _ = max(values, key=lambda pair: (pair[1], pair[0].kind in (Action.CHECK, Action.CALL)))
    return Decision(opponent.mode, view, choice, chance, values, estimate, reads)
