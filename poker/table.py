"""The public table view and the session controls used by the Streamlit frontend."""

from dataclasses import dataclass
from math import ceil
from time import monotonic

from .cards import RANK_NAMES, RANKS, SUIT_NAMES, card_text, describe_rank, hand_rank
from .demo import DEMOS, load_demo
from .engine import AI, BIG_BLIND, HUMAN, SMALL_BLIND, Action, Event
from .match import Match
from .opponent import ADAPTIVE_RAISES, SCOUT_HANDS, Mode
from .review import explain
from .strategy import Decision

TURN_SECONDS = 60
EXTRA_SECONDS = 30


def _card(card: int) -> dict:
    suit, rank = divmod(card, 13)
    return {"rank": RANKS[rank].replace("T", "10"), "suit": SUIT_NAMES[suit],
            "name": f"{RANK_NAMES[rank + 2]} of {SUIT_NAMES[suit]}"}


def _event(event: Event) -> dict:
    if event.seat is None:
        text = "Board · " + " ".join(card_text(c) for c in event.cards)
    else:
        who = "You" if event.seat == HUMAN else "AI"
        if event.kind in ("small blind", "big blind"):
            what = f"{event.kind} {event.cost}"
        else:
            what = event.kind.title()
            if event.kind == Action.RAISE:
                what += f" to {event.total}"
            elif event.cost:
                what += f" {event.cost}"
        text = f"{who} · {what}"
    return {"street": event.street.label, "text": text}


def _decision(d: Decision) -> dict:
    return {"street": d.street.label, "choice": d.choice.label, "mode": d.mode.value,
            "win": d.showdown.win_probability, "tie": d.showdown.tie_probability,
            "loss": d.showdown.loss_probability,
            "trials": d.showdown.trials, "exact": d.showdown.exact, "fold": d.fold_probability,
            "values": [{"label": m.label, "value": v, "chosen": m == d.choice} for m, v in d.values]}


def _recent_ai_moves(history: list[Event]) -> list[dict]:
    """Keep consecutive AI actions together when a call also advances the street."""
    moves = []
    for event in reversed(history):
        if event.seat is None or event.kind in ("small blind", "big blind"):
            continue
        if event.seat == HUMAN:
            if moves:
                break
            continue
        labels = {Action.BET: f"Bet {event.cost}", Action.RAISE: f"Raised to {event.total}",
                  Action.CALL: f"Called {event.cost}", Action.CHECK: "Checked", Action.FOLD: "Folded"}
        moves.append({"kind": event.kind, "text": labels[event.kind], "street": event.street.label})
    return list(reversed(moves))


def _record(match: Match) -> dict:
    hand = match.hand
    result = hand.result
    summary, net = "In play", None
    review = None
    decisions = [_decision(d) for d in match.decisions]
    if result:
        net = hand.stacks[HUMAN] - hand.starting_stacks[HUMAN]
        if len(result.winners) == 2:
            summary = f"Split pot · {result.pot} chips"
        else:
            winner = "You win" if result.winners[0] == HUMAN else "Poker AI wins"
            summary = f"{winner} {result.pot} chips"
        ending = "Showdown" if result.ranks is not None else (
            "Poker AI folded" if result.winners == (HUMAN,) else "You folded")
        review = {"cards": [_card(c) for c in hand.holes[AI]], "ending": ending,
                  "mode": match.opponent.mode.value, "replies": len(match.decision_replies)}
        for i, decision in enumerate(match.decisions):
            decisions[i]["analysis"] = explain(decision, match.decision_replies.get(i))
    return {"number": match.number, "summary": summary, "net": net,
            "pot": result.pot if result else hand.pot,
            "events": [_event(event) for event in hand.history],
            "review": review, "decisions": decisions}


@dataclass
class SavedGame:
    match: Match
    archive: list[dict]
    status: str
    notice: str
    extended: bool
    remaining: float


class TableSession:
    def __init__(self, match: Match | None = None, *, clock=monotonic):
        self.match = match if match is not None else Match()
        self.clock = clock
        self.revision = 0
        self.status = "playing"
        self.archive: list[dict] = []
        self.notice = ""
        self.demo_key: str | None = None
        self._demo_hand = 0
        self._saved_game: SavedGame | None = None
        self._new_turn()

    def _new_turn(self) -> None:
        self.extended = False
        self.deadline = self.clock() + TURN_SECONDS

    def seconds_left(self) -> int:
        return max(0, ceil(self.deadline - self.clock()))

    def _next(self) -> None:
        record = _record(self.match)
        self.match.next_hand()
        self.archive.append(record)
        self._new_turn()

    def _load_demo(self, key: str) -> None:
        demo_match = load_demo(key)
        if self._saved_game is None:
            self._saved_game = SavedGame(self.match, self.archive, self.status, self.notice,
                                         self.extended, max(0.0, self.deadline - self.clock()))
        self.match = demo_match
        self.demo_key = key
        self._demo_hand = demo_match.number
        self.archive = []
        self.status = "playing"
        self.notice = ""
        self._new_turn()

    def _return_to_game(self, saved: SavedGame) -> None:
        self.match, self.archive = saved.match, saved.archive
        self.status, self.notice = saved.status, saved.notice
        self.extended, self.deadline = saved.extended, self.clock() + saved.remaining
        self.demo_key = None
        self._demo_hand = 0
        self._saved_game = None

    def dispatch(self, command: dict) -> bool:
        """Apply an event once. Stale clicks cannot act on the next turn."""
        if not isinstance(command, dict) or command.get("revision") != self.revision:
            return False
        op = command.get("op")
        hand = self.match.hand
        running = self.status == "playing"
        in_turn = running and hand.turn == HUMAN
        if op == "load_demo":
            key = command.get("key")
            if not isinstance(key, str) or key not in DEMOS:
                return False
            self._load_demo(key)
        elif op == "return_game" and self._saved_game is not None:
            self._return_to_game(self._saved_game)
        elif in_turn and self.demo_key is None and self.seconds_left() == 0:
            free = any(m.kind == Action.CHECK for m in hand.legal_moves())
            kind = Action.CHECK if free else Action.FOLD
            self.match.play(kind, record_reply=False)
            self.notice = f"Time expired · automatic {kind.value}"
            self._new_turn()
        elif op == "act" and in_turn:
            try:
                kind = Action(command.get("kind"))
                self.match.play(kind, command.get("total"))
            except (ValueError, TypeError):
                return False
            self.notice = ""
            self._new_turn()
        elif op == "next" and running and hand.result is not None:
            self.notice = ""
            self._next()
        elif op == "stop" and running and self.demo_key is None:
            self.match.leave_hand()
            self.status = "stopped"
            self.notice = ""
        elif op == "new" and self.status == "stopped":
            self.match = Match(budget=self.match.budget)
            self.archive.clear()
            self.status = "playing"
            self.notice = ""
            self._new_turn()
        elif op == "extra" and in_turn and self.demo_key is None and not self.extended:
            self.deadline += EXTRA_SECONDS
            self.extended = True
        else:
            return False
        self.revision += 1
        return True

    def view(self) -> dict:
        match, hand = self.match, self.match.hand
        result = hand.result
        showdown = result is not None and result.ranks is not None
        seats = []
        for seat in (HUMAN, AI):
            reveal = seat == HUMAN or result is not None
            cards = [_card(c) for c in hand.holes[seat]] if reveal else []
            rank = ""
            if reveal and len(hand.board) >= 3:
                rank = describe_rank(hand_rank(hand.holes[seat] + hand.board))
            seats.append({"stack": hand.stacks[seat], "bet": hand.bets[seat], "dealer": hand.button == seat,
                          "cards": cards, "hand_name": rank, "winner": bool(result and seat in result.winners)})
        limits = hand.wager_range()
        sizing = None
        if hand.turn == HUMAN and limits:
            sizing = {"min": limits.minimum, "max": limits.maximum, "half": limits.pot_fraction(1, 2),
                      "three_quarters": limits.pot_fraction(3, 4), "pot": limits.pot_fraction(1, 1)}
        opp = match.opponent
        if opp.mode == Mode.PROBABILITY:
            progress = f"Scouting hand {match.number} of {SCOUT_HANDS}"
        else:
            progress = f"{opp.responses[Action.RAISE]} raise replies"
            if opp.mode == Mode.RISK:
                progress += f" · {ADAPTIVE_RAISES} to adapt"
        current = _record(match)
        detail = ""
        if result:
            if len(result.winners) == 2:
                if result.payouts[HUMAN] == result.payouts[AI]:
                    detail = f"Each player receives {result.payouts[HUMAN]} chips."
                else:
                    detail = f"You receive {result.payouts[HUMAN]} chips. Poker AI receives {result.payouts[AI]}."
            elif showdown:
                detail = describe_rank(result.ranks[result.winners[0]]) + " wins at showdown."
            else:
                detail = "Poker AI folded." if result.winners[0] == HUMAN else "You folded."
        demo = None
        if self.demo_key is not None:
            preset = DEMOS[self.demo_key]
            at_checkpoint = match.number == self._demo_hand
            suggestion = preset.suggested_action if at_checkpoint and not result and not match.decisions else None
            bluff = sizing["pot"] if suggestion == Action.BET and sizing else None
            demo = {"key": self.demo_key, "name": preset.name, "checkpoint": at_checkpoint,
                    "prior_hands": self._demo_hand - 1, "bluff": bluff, "suggested_action": suggestion,
                    "compare_with": preset.compare_with}
        return {"revision": self.revision, "number": match.number, "phase": hand.street.label,
                "demo": demo, "demo_options": [{"key": key, "name": item.name, "description": item.description}
                                               for key, item in DEMOS.items()],
                "status": self.status, "notice": self.notice, "seats": seats, "board": [_card(c) for c in hand.board],
                "pot": current["pot"], "collected": current["pot"] - sum(hand.bets),
                "finished": result is not None, "showdown": showdown, "summary": current["summary"], "outcome_detail": detail,
                "rebuy": bool(result and min(hand.stacks) == 0), "blinds": [SMALL_BLIND, BIG_BLIND],
                "mode": opp.mode.value, "progress": progress, "decisions": current["decisions"], "review": current["review"],
                "history": current["events"], "ledger": self.archive, "ai_moves": _recent_ai_moves(hand.history),
                "net": current["net"], "sizing": sizing,
                "actions": {m.kind.value: m.cost for m in hand.legal_moves()} if hand.turn == HUMAN else {},
                "clock": {"enabled": demo is None, "seconds": self.seconds_left() if demo is None else None,
                          "extended": self.extended, "extra": EXTRA_SECONDS}}
