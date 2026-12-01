"""Showdown chance nodes use only the deciding player's information."""

from dataclasses import dataclass
from itertools import combinations
from math import comb
from random import Random

from .cards import DECK, hand_rank
from .ranges import RangeRead, likelihood_tables


@dataclass(frozen=True)
class Showdown:
    wins: int
    ties: int
    losses: int
    exact: bool = False
    weighted_probabilities: tuple[float, float, float] | None = None

    @property
    def trials(self) -> int:
        return self.wins + self.ties + self.losses

    @property
    def win_probability(self) -> float:
        if self.weighted_probabilities is not None:
            return self.weighted_probabilities[0]
        return self.wins / self.trials

    @property
    def tie_probability(self) -> float:
        if self.weighted_probabilities is not None:
            return self.weighted_probabilities[1]
        return self.ties / self.trials

    @property
    def loss_probability(self) -> float:
        if self.weighted_probabilities is not None:
            return self.weighted_probabilities[2]
        return self.losses / self.trials

    @property
    def uniform_equity(self) -> float:
        return (self.wins + 0.5 * self.ties) / self.trials

    @property
    def equity(self) -> float:
        if self.weighted_probabilities is None:
            return self.uniform_equity
        win, tie, _ = self.weighted_probabilities
        return win + 0.5 * tie

    def net_chips(self, final_pot: int, additional_cost: int) -> float:
        return self.equity * final_pot - additional_cost


def estimate_showdown(hole: tuple[int, ...], board: tuple[int, ...], rng: Random,
                      budget: int, reads: tuple[RangeRead, ...] = ()) -> Showdown:
    if budget < 1:
        raise ValueError("The simulation budget must be positive.")
    known = set(hole + board)
    unseen = [card for card in DECK if card not in known]
    missing = 5 - len(board)
    exact = missing == 0 and budget >= comb(len(unseen), 2)
    if exact:
        draws = combinations(unseen, 2)
    else:
        # The first two cards are the opponent's. The rest complete the same board.
        draws = (rng.sample(unseen, 2 + missing) for _ in range(budget))
    river_rank = hand_rank(hole + board) if missing == 0 else None
    tables = tuple(likelihood_tables(reads))
    masses = [0.0, 0.0, 0.0]
    wins = ties = trials = 0
    for draw in draws:
        complete_board = board + tuple(draw[2:])
        hero = river_rank if river_rank is not None else hand_rank(hole + complete_board)
        pair = tuple(draw[:2])
        villain = hand_rank(pair + complete_board)
        wins += hero > villain
        ties += hero == villain
        trials += 1
        if tables:
            key = tuple(sorted(pair))
            weight = 1.0
            for tiers, ratios in tables:
                weight *= ratios[tiers[key]]
            outcome = 0 if hero > villain else 1 if hero == villain else 2
            masses[outcome] += weight
    probabilities = None
    if tables:
        total = sum(masses)
        probabilities = (masses[0] / total, masses[1] / total, masses[2] / total)
    return Showdown(wins, ties, trials - wins - ties, exact, probabilities)
