"""Explain a completed hand using the solver inputs recorded before each move."""

from .cards import card_text
from .engine import Action, Move
from .opponent import MIN_SCOUT_RESPONSES, Mode
from .ranges import RangeRead
from .strategy import ATTACK_AT, CALL_AT, Decision, action_value


def _chips(count: int) -> str:
    return f"{count} chip" if count == 1 else f"{count} chips"


def _move_text(move: Move) -> str:
    return {Action.FOLD: "folding", Action.CHECK: "checking", Action.CALL: f"calling {move.cost}",
            Action.BET: f"betting {move.cost}", Action.RAISE: f"raising to {move.total}"}[move.kind]


def _probability_reason(d: Decision) -> str:
    win = f"{d.showdown.win_probability:.2%}"
    if d.choice.aggressive:
        return (f"The AI estimated a {win} chance of winning outright. That met its "
                f"{ATTACK_AT:.0%} threshold to bet or raise.")
    if d.choice.kind == Action.FOLD:
        price = max(d.view.bets) - d.view.bets[d.view.seat]
        return (f"Calling cost {_chips(price)}. The AI estimated a {win} chance of winning "
                f"outright, below its {CALL_AT:.0%} threshold to call.")
    if any(move.aggressive for move in d.view.legal):
        limit = f"Its {win} win estimate was below the {ATTACK_AT:.0%} threshold to bet or raise."
    else:
        limit = "The effective stacks left no room for a further bet or raise."
    if d.choice.kind == Action.CHECK:
        return f"{limit} Checking let the AI continue for free."
    return (f"{limit} The {win} win chance met the {CALL_AT:.0%} call threshold, "
            f"so the AI paid {_chips(d.choice.cost)}.")


def _value_reason(d: Decision) -> str:
    best = dict(d.values)[d.choice]
    picked = _move_text(d.choice).capitalize()
    alternatives = [pair for pair in d.values if pair[0] != d.choice]
    if not alternatives:
        return f"{picked} was the only legal move. Its expected return was {best:+.2f} chips."
    runner, other = max(alternatives, key=lambda pair: pair[1])
    if best == other:
        rule = ("The tie-break favors seeing the cards with a check or call."
                if d.choice.kind in (Action.CHECK, Action.CALL)
                else "The tied moves had no check or call, so the AI took the first in its move list.")
        return f"{picked} and {_move_text(runner)} tied at {best:+.2f} expected chips. {rule}"
    reason = (f"{picked} had the highest expected return at {best:+.2f} chips. "
              f"The next best choice was {_move_text(runner)} at {other:+.2f}.")
    if round(best, 2) == round(other, 2):
        reason += " The difference was less than 0.01 chip before rounding."
    return reason


def _opponent_read(d: Decision) -> dict | None:
    estimate = d.fold_estimate
    if estimate is None:
        return None
    wager = next(move for move, _ in d.values if move.aggressive)
    noun = "raises" if wager.kind == Action.RAISE else "opening bets"
    if d.mode == Mode.ADAPTIVE:
        source = (f"The PyTorch model used {estimate.observations} recent labeled replies. "
                  f"Its inputs were the street ({d.street.label.lower()}), the price of calling as a share of "
                  f"the pot ({estimate.wager.features[1]:.1%}, capped at 200%), your smoothed fold "
                  f"rate against {noun} ({estimate.wager.features[2]:.1%}), and the wager type.")
    elif estimate.observations < MIN_SCOUT_RESPONSES:
        source = (f"The AI had {estimate.observations} scouting replies to {noun}. It uses the "
                  f"default fold rate when there are fewer than {MIN_SCOUT_RESPONSES}.")
    else:
        source = (f"The AI used the smoothed fold rate it froze after scouting, based on "
                  f"{estimate.observations} replies to {noun}.")
    opponent_cost = wager.total - d.view.bets[1 - d.view.seat]
    called = d.showdown.net_chips(d.view.pot + wager.cost + opponent_cost, wager.cost)
    scouting = None
    if estimate.scouting_probability is not None:
        prior = estimate.scouting_probability
        scouting = {"fold": prior, "value": action_value(d.view, wager, d.showdown, prior)}
    return {"wager": wager.label, "source": source, "fold_net": d.view.pot, "call_net": called,
            "scouting": scouting, "street_folds": estimate.street_folds, "street_replies": estimate.street_replies}


def _range_note(read: RangeRead) -> str:
    turn = read.turn
    if turn.wager == Action.RAISE:
        action = f"raised by {turn.fraction:.0%} of the pot after calling"
    else:
        action = f"bet {turn.fraction:.0%} of the pot"
    note = f"{turn.street.label} · You {action}."
    if read.opportunities:
        size = ("of any size", "of at least half the pot", "of at least the pot",
                "of at least twice the pot")[turn.band]
        note += (f" You made {turn.wager.value}s {size} on {read.bets} of "
                 f"{read.opportunities} comparable opportunities in earlier hands.")
    else:
        note += " The AI used its starting estimate for this size."
    if read.shown:
        note += (f" At showdown, {read.shown_weak} of {read.shown} earlier wagers in this size "
                 "band had cards ranked in the weaker half when you made the wager.")
    return note


def explain(d: Decision, reply: Action | None) -> dict:
    """Use only the saved decision for estimates. A later reply is a separate observation."""
    chance, view = d.showdown, d.view
    reply_text = None
    if reply is not None:
        verb = {Action.FOLD: "folded", Action.CALL: "called", Action.RAISE: "reraised"}[reply]
        label = "fold" if reply == Action.FOLD else "non-fold"
        reply_text = f"You {verb}. The AI recorded a {label} example for future decisions."
    price = max(view.bets) - view.bets[view.seat]
    last_read = d.range_reads[-1] if d.range_reads else None
    shown = None
    if last_read is not None and last_read.turn.street == d.street and last_read.shown:
        shown = {"weak": last_read.shown_weak, "total": last_read.shown}
    return {"reason": _probability_reason(d) if d.mode == Mode.PROBABILITY else _value_reason(d),
            "pot": view.pot, "to_call": price,
            "break_even": price / (view.pot + price) if price and d.values else None,
            "uniform_equity": chance.uniform_equity,
            "similar_showdowns": shown,
            "range_notes": [_range_note(read) for read in d.range_reads],
            "board": [card_text(card) for card in view.board], "legal": [m.label for m in view.legal],
            "wins": chance.wins, "ties": chance.ties, "losses": chance.losses,
            "equity": chance.equity, "opponent": _opponent_read(d), "reply": reply_text}
