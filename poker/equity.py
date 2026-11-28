"""Showdown chance nodes use only the deciding player's information."""

from dataclasses import dataclass
from itertools import combinations
from math import comb
from random import Random

from .cards import DECK, hand_rank


@dataclass(frozen=True)
class Showdown:
    wins: int
    ties: int
    losses: int
    exact: bool = False

    @property
    def trials(self) -> int:
        return self.wins + self.ties + self.losses

    @property
    def win_probability(self) -> float:
        return self.wins / self.trials

    @property
    def equity(self) -> float:
        return (self.wins + 0.5 * self.ties) / self.trials

    def net_chips(self, final_pot: int, additional_cost: int) -> float:
        return self.equity * final_pot - additional_cost


def estimate_showdown(hole: tuple[int, ...], board: tuple[int, ...], rng: Random,
                      budget: int) -> Showdown:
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
    wins = ties = trials = 0
    for draw in draws:
        complete_board = board + tuple(draw[2:])
        hero = river_rank if river_rank is not None else hand_rank(hole + complete_board)
        villain = hand_rank(tuple(draw[:2]) + complete_board)
        wins += hero > villain
        ties += hero == villain
        trials += 1
    return Showdown(wins, ties, trials - wins - ties, exact)
