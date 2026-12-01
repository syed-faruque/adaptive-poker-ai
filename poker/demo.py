"""Restore playable river positions and the opponent observations available at each one."""

import json
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from random import Random

from .engine import AI, BUY_IN, HUMAN, Action, Hand, Move
from .match import Match, finish_hand
from .opponent import SCOUT_HANDS, Opponent


def _missed_straight() -> Hand:
    hand = Hand((30, 2 * BUY_IN - 30), HUMAN, Random(4932))
    hand.act(Action.RAISE, 10)
    hand.act(Action.CALL)
    for _ in range(5):
        hand.act(Action.CHECK)
    return hand


def _missed_flush() -> Hand:
    # The AI is on the button. After the flop and turn check through, the human
    # can check the river to it or lead out using the normal betting controls.
    hand = Hand((BUY_IN, BUY_IN), AI, Random(217))
    hand.act(Action.RAISE, 4)
    hand.act(Action.CALL)
    for _ in range(4):
        hand.act(Action.CHECK)
    return hand


@dataclass(frozen=True)
class Demo:
    name: str
    description: str
    position: Callable[[], Hand]
    history_file: str
    suggested_action: Action
    compare_with: str | None = None
    hand_limit: int | None = None


DEMOS = {
    "frequent-bluffer": Demo("Frequent bluffer", "Play after the AI has seen repeated river bluffs.",
                             _missed_straight, "bluffer_history.json", Action.BET, compare_with="before-bluffs"),
    "before-bluffs": Demo("Before the bluffs", "Play the same river just after the scouting period.",
                          _missed_straight, "bluffer_history.json", Action.BET, compare_with="frequent-bluffer",
                          hand_limit=SCOUT_HANDS),
    "frequent-folder": Demo("Frequent folder", "Check the river and see how past folds affect the AI’s bet.",
                            _missed_flush, "folder_history.json", Action.CHECK),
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
    demo = DEMOS[key]
    recording = json.loads(Path(__file__).with_name(demo.history_file).read_text(encoding="utf-8"))
    hands = recording["hands"][:demo.hand_limit]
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
    return Match(opening_hand=DEMOS[key].position(), opponent=deepcopy(profile), completed_hands=count,
                 deal_seed=8541, simulation_seed=3128)
