"""Restore two points in a recorded player's history at the same playable river."""

import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from random import Random

from .engine import AI, BUY_IN, HUMAN, Action, Hand, Move
from .match import Match, finish_hand
from .opponent import SCOUT_HANDS, Opponent


DEMOS = {
    "frequent-bluffer": ("Frequent bluffer", "Play after the AI has seen repeated river bluffs."),
    "before-bluffs": ("Before the bluffs", "Play the same river just after the scouting period."),
}


def _replay(hand: Hand, actions: list[str | int], opponent: Opponent) -> None:
    """Integers in the recording are street wager totals. The other entries are action names."""
    pending = None
    for action in actions:
        seat = hand.turn
        total = action if isinstance(action, int) else None
        if total is None:
            kind = Action(action)
        else:
            kind = Action.RAISE if max(hand.bets) else Action.BET
        if seat == AI and total is not None:
            move = Move(kind, total - hand.bets[AI], total)
            pending = opponent.wager(hand.view(AI), move)
        hand.act(kind, total)
        if seat == HUMAN and pending is not None:
            opponent.observe(pending, kind)
            pending = None


@lru_cache(maxsize=len(DEMOS))
def _profile(key: str) -> tuple[int, Opponent]:
    # These are actions from a seeded match between the normal AI and a simulated
    # player. Replaying them restores the original public observations and mode gates.
    recording = json.loads(Path(__file__).with_name("bluffer_history.json").read_text(encoding="utf-8"))
    hands = recording["hands"][:SCOUT_HANDS] if key == "before-bluffs" else recording["hands"]
    rng = Random(recording["deal_seed"])
    opponent = Opponent()
    stacks = (BUY_IN, BUY_IN)
    button = HUMAN
    for number, actions in enumerate(hands, 1):
        opponent.begin_hand(number)
        hand = Hand(stacks, button, rng)
        _replay(hand, actions, opponent)
        stacks = finish_hand(hand, opponent)
        button = 1 - button
    return len(hands), opponent


def load_demo(key: str) -> Match:
    if key not in DEMOS:
        raise ValueError("Unknown demo hand.")
    count, profile = _profile(key)
    # Both checkpoints use an identical deal and legal lead-in. Play resumes
    # after the river check with 20 in the pot and 20 effective chips behind.
    hand = Hand((30, 2 * BUY_IN - 30), HUMAN, Random(4932))
    hand.act(Action.RAISE, 10)
    hand.act(Action.CALL)
    for _ in range(5):
        hand.act(Action.CHECK)
    return Match(opening_hand=hand, opponent=deepcopy(profile), completed_hands=count,
                 deal_seed=8541, simulation_seed=3128)
