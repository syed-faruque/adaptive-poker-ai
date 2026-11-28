"""Cards are integers from 0 to 51, grouped by suit and then by rank."""

from collections.abc import Iterable

DECK = tuple(range(52))
RANKS = "23456789TJQKA"
SUITS = "♣♦♥♠"
SUIT_NAMES = ("clubs", "diamonds", "hearts", "spades")
RANK_NAMES = ("", "", "two", "three", "four", "five", "six", "seven",
              "eight", "nine", "ten", "jack", "queen", "king", "ace")
PLURALS = ("", "", "twos", "threes", "fours", "fives", "sixes", "sevens",
           "eights", "nines", "tens", "jacks", "queens", "kings", "aces")

Rank = tuple[int, ...]


def card_text(card: int) -> str:
    return RANKS[card % 13].replace("T", "10") + SUITS[card // 13]


def _straight_high(ranks: set[int]) -> int:
    if 14 in ranks:
        ranks = ranks | {1}
    run = 0
    for rank in range(14, 0, -1):
        run = run + 1 if rank in ranks else 0
        if run == 5:
            return rank + 4
    return 0


def hand_rank(cards: Iterable[int]) -> Rank:
    """Rank the best five of five to seven cards. Tuples compare lexicographically."""
    counts = [0] * 15
    suits: list[list[int]] = [[], [], [], []]
    for card in cards:
        suit, index = divmod(card, 13)
        rank = index + 2
        counts[rank] += 1
        suits[suit].append(rank)
    ranks = [r for r in range(14, 1, -1) if counts[r]]
    flush = next((s for s in suits if len(s) >= 5), None)
    if flush:
        high = _straight_high(set(flush))
        if high:
            return (8, high)
    quads = [r for r in ranks if counts[r] == 4]
    if quads:
        return (7, quads[0], next(r for r in ranks if r != quads[0]))
    trips = [r for r in ranks if counts[r] == 3]
    pairs = [r for r in ranks if counts[r] >= 2]
    if trips and len(pairs) >= 2:
        return (6, trips[0], next(r for r in pairs if r != trips[0]))
    if flush:
        return (5, *sorted(flush, reverse=True)[:5])
    high = _straight_high(set(ranks))
    if high:
        return (4, high)
    if trips:
        return (3, trips[0], *[r for r in ranks if r != trips[0]][:2])
    if len(pairs) >= 2:
        return (2, *pairs[:2], next(r for r in ranks if r not in pairs[:2]))
    if pairs:
        return (1, pairs[0], *[r for r in ranks if r != pairs[0]][:3])
    return (0, *ranks[:5])


def describe_rank(rank: Rank) -> str:
    kind, high, *_ = rank
    if kind == 8:
        return "Royal flush" if high == 14 else f"{RANK_NAMES[high].title()}-high straight flush"
    if kind == 7:
        return f"Four {PLURALS[high]}"
    if kind == 6:
        return f"{PLURALS[high].title()} full of {PLURALS[rank[2]]}"
    if kind == 5:
        return f"{RANK_NAMES[high].title()}-high flush"
    if kind == 4:
        return f"{RANK_NAMES[high].title()}-high straight"
    if kind == 3:
        return f"Three {PLURALS[high]}"
    if kind == 2:
        return f"Two pair, {PLURALS[high]} and {PLURALS[rank[2]]}"
    if kind == 1:
        return f"Pair of {PLURALS[high]}"
    return f"{RANK_NAMES[high].title()} high"
