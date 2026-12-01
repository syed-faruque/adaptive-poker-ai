"""Estimate which opposing hands fit a player's public bets and raises."""

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations, groupby
from operator import itemgetter

from .cards import DECK, hand_rank
from .engine import Action, Event, Street


# Lower bounds in fractions of the pot after calling, and starting frequencies
# for taking an aggressive action of at least that size when it is available.
SIZE_BANDS = (0.0, 0.5, 1.0, 2.0)
PRIOR_FREQUENCIES = (0.55, 0.32, 0.18, 0.10)
FREQUENCY_PRIOR = 8
SHOWDOWN_PRIOR = 8
UNIFORM_SHARE = 0.26
TIER_SHARES = (0.5, 0.25, 0.25)  # Weaker half, next quarter, strongest quarter.


@dataclass(frozen=True)
class BettingTurn:
    street: Street
    board: tuple[int, ...]
    wager: Action          # The aggressive option available, even if the player checked or called.
    fraction: float        # Zero if the player passed up the aggressive option.
    maximum: float         # Largest fraction the effective stacks would allow.

    @property
    def band(self) -> int:
        return sum(self.fraction >= cut for cut in SIZE_BANDS[1:])


def betting_turns(history: Iterable[Event], seat: int) -> Iterator[BettingTurn]:
    board: tuple[int, ...] = ()
    for event in history:
        if event.kind == "deal":
            board += event.cards
        limits = event.wager_range
        if event.seat != seat or limits is None:
            continue
        wager = Action.RAISE if limits.highest else Action.BET
        extra = event.total - limits.highest if event.kind == wager else 0
        yield BettingTurn(event.street, board, wager, extra / limits.pot_after_call,
                          (limits.maximum - limits.highest) / limits.pot_after_call)


def _starting_score(pair: tuple[int, int]) -> float:
    high, low = sorted((card % 13 + 2 for card in pair), reverse=True)
    if high == low:
        return 1.5 * high + 9
    suited = pair[0] // 13 == pair[1] // 13
    return high + 0.5 * low + 2 * suited + max(0, 3 - (high - low))


@lru_cache(maxsize=32)
def hand_tiers(board: tuple[int, ...]) -> dict[tuple[int, int], int]:
    """Rank hands on the board that existed when the wager was made. Equal hands share a tier."""
    pairs = combinations((card for card in DECK if card not in board), 2)
    ranked = sorted(((hand_rank(pair + board) if board else _starting_score(pair), pair)
                     for pair in pairs), key=itemgetter(0))
    tiers = {}
    start = 0
    for _, group in groupby(ranked, key=itemgetter(0)):
        tied = [pair for _, pair in group]
        percentile = (start + len(tied) / 2) / len(ranked)
        tier = int(percentile >= 0.5) + int(percentile >= 0.75)
        tiers.update((pair, tier) for pair in tied)
        start += len(tied)
    return tiers


@dataclass(frozen=True)
class PastTurn:
    turn: BettingTurn
    shown_tier: int | None


def completed_turns(history: Iterable[Event], seat: int,
                    shown_hole: tuple[int, int] | None) -> Iterator[PastTurn]:
    for turn in betting_turns(history, seat):
        tier = None
        if turn.fraction and shown_hole is not None:
            tier = hand_tiers(turn.board)[tuple(sorted(shown_hole))]
        yield PastTurn(turn, tier)


@dataclass(frozen=True)
class RangeRead:
    turn: BettingTurn
    opportunities: int
    bets: int
    shown: int
    shown_weak: int
    tier_probabilities: tuple[float, ...]


def _read(turn: BettingTurn, past: Sequence[PastTurn]) -> RangeRead:
    band = turn.band
    minimum = SIZE_BANDS[band]
    opportunities = bets = 0
    shown: Counter[int] = Counter()
    for obs in past:
        old = obs.turn
        if old.street != turn.street or old.wager != turn.wager or old.maximum < minimum:
            continue
        opportunities += 1
        if old.fraction and old.band >= band:
            bets += 1
            if old.band == band and obs.shown_tier is not None:
                shown[obs.shown_tier] += 1

    frequency = (bets + FREQUENCY_PRIOR * PRIOR_FREQUENCIES[band]) / (opportunities + FREQUENCY_PRIOR)
    # The strength percentile of a uniformly dealt hand is uniform. A value-heavy
    # bettor concentrates mass at the strong end (CDF = percentile ** exponent).
    # Betting every opportunity tends back toward the full distribution.
    exponent = 1 / frequency
    lower, upper = 0.5 ** exponent, 0.75 ** exponent
    value_shares = (lower, upper - lower, 1 - upper)
    prior = [(1 - UNIFORM_SHARE) * value + UNIFORM_SHARE * uniform
             for value, uniform in zip(value_shares, TIER_SHARES)]
    count = shown.total()
    probabilities = tuple((SHOWDOWN_PRIOR * share + shown[i]) / (SHOWDOWN_PRIOR + count)
                          for i, share in enumerate(prior))
    return RangeRead(turn, opportunities, bets, count, shown[0], probabilities)


def read_range(history: Iterable[Event], seat: int, past: Sequence[PastTurn]) -> tuple[RangeRead, ...]:
    # Repeated raises on one street concern the same cards. Use the largest signal once.
    biggest: dict[Street, BettingTurn] = {}
    for turn in betting_turns(history, seat):
        if turn.fraction and (turn.street not in biggest or turn.fraction >= biggest[turn.street].fraction):
            biggest[turn.street] = turn
    return tuple(_read(turn, past) for turn in biggest.values())


def likelihood_tables(reads: tuple[RangeRead, ...]):
    for i, read in enumerate(reads):
        # Earlier bets on this hand are correlated with the latest one. Discount
        # their likelihood ratios while preserving their direction.
        power = 1.0 if i == len(reads) - 1 else 0.5
        ratios = tuple((mass / share) ** power
                       for mass, share in zip(read.tier_probabilities, TIER_SHARES))
        yield hand_tiers(read.turn.board), ratios
