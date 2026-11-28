from html import escape
from pathlib import Path

import streamlit as st

from poker.cards import RANK_NAMES, RANKS, SUIT_NAMES, SUITS, card_text, describe_rank
from poker.engine import AI, BIG_BLIND, BUY_IN, HUMAN, SMALL_BLIND, Action, Event, Hand
from poker.match import Match
from poker.opponent import ADAPTIVE_RAISES, BASE_FOLD, MIN_SCOUT_RESPONSES, SCOUT_HANDS, Mode
from poker.strategy import ATTACK_AT, CALL_AT, Decision


st.set_page_config(page_title="Adaptive Poker AI", page_icon="♣", layout="wide")
st.html(Path(__file__).with_name("table.css"))


def card_face(card: int) -> str:
    suit, rank = divmod(card, 13)
    color = "red" if suit in (1, 2) else "black"
    label = f"{RANK_NAMES[rank + 2]} of {SUIT_NAMES[suit]}"
    return (f'<span class="playing-card {color}" role="img" aria-label="{label}">'
            f'<b>{RANKS[rank].replace("T", "10")}</b><i>{SUITS[suit]}</i></span>')


def card_back() -> str:
    return '<span class="playing-card card-back" role="img" aria-label="Hidden opponent card"></span>'


def seat_row(hand: Hand, seat: int) -> str:
    name = "You" if seat == HUMAN else "Poker AI"
    position = "Dealer · small blind" if hand.button == seat else "Big blind"
    reveal = seat == HUMAN or (hand.result is not None and hand.result.ranks is not None)
    cards = "".join(card_face(c) for c in hand.holes[seat]) if reveal else card_back() * 2
    best = ""
    if hand.result is not None and hand.result.ranks is not None:
        best = f'<span class="made-hand">{describe_rank(hand.result.ranks[seat])}</span>'
    return (f'<div class="seat"><div><div class="seat-name">{name}</div>'
            f'<div class="seat-meta"><strong>{hand.stacks[seat]} chips</strong><span>·</span>'
            f'{position}</div>{best}</div><div class="hole-cards">{cards}</div></div>')


def table_html(match: Match) -> str:
    hand = match.hand
    board = "".join(card_face(c) for c in hand.board)
    blank = '<span class="playing-card board-slot" aria-hidden="true"></span>'
    board += blank * (5 - len(hand.board))
    pot = hand.result.pot if hand.result else hand.pot
    pot_label = "Awarded pot" if hand.result else "Pot"
    stage = "Showdown" if hand.result and hand.result.ranks else hand.street.label
    return (f'<section class="felt" aria-label="Poker table"><div class="felt-top">'
            f'<span>Hand {match.number:02d}</span><span><i></i>{stage}</span></div>'
            f'{seat_row(hand, AI)}<div class="board-zone"><div class="pot">'
            f'<span class="chip-token" aria-hidden="true"></span>{pot_label} <b>{pot}</b></div>'
            f'<div class="board" aria-label="Community cards">{board}</div></div>'
            f'{seat_row(hand, HUMAN)}</section>')


def outcome(hand: Hand) -> tuple[str, str]:
    result = hand.result
    assert result is not None
    if len(result.winners) == 2:
        if result.payouts[HUMAN] == result.payouts[AI]:
            return "Split pot", f"Each player receives {result.payouts[HUMAN]} chips."
        return "Split pot", f"You receive {result.payouts[HUMAN]} chips. The AI receives {result.payouts[AI]}."
    winner = result.winners[0]
    title = ("You win" if winner == HUMAN else "Poker AI wins") + f" {result.pot} chips"
    if result.ranks is None:
        return title, "Poker AI folded." if winner == HUMAN else "You folded."
    return title, describe_rank(result.ranks[winner]) + " wins at showdown."


def decision_html(d: Decision) -> str:
    label = f"{d.street.label} · {d.choice.label}"
    if d.mode == Mode.PROBABILITY:
        p = d.showdown.win_probability
        tie = d.showdown.ties / d.showdown.trials
        count = f"{d.showdown.trials:,}"
        sample = f"all {count} opponent hands" if d.showdown.exact else f"{count} sampled deals"
        return (f'<div class="read-heading">Showdown win chance</div><div class="probability">{p:.1%}</div>'
                f'<div class="meter" aria-hidden="true"><i style="width:{100*p:.2f}%"></i></div>'
                f'<div class="fine">{tie:.1%} tie · {sample}</div>'
                f'<div class="decision-line">AI decision <strong>{label}</strong></div>')
    rows = []
    for move, value in d.values:
        chosen = move == d.choice
        cls = " chosen" if chosen else ""
        marker = '<span class="pick" aria-label="AI choice">✓</span>' if chosen else ""
        rows.append(f'<tr class="{cls}"><td>{move.label} {marker}</td><td>{value:+.2f}</td></tr>')
    p_fold = (f'<div class="fine">Estimated fold chance facing the AI’s wager '
              f'<strong>{d.fold_probability:.1%}</strong></div>' if d.fold_probability is not None else "")
    return (f'<div class="read-heading">Expected net chips</div><table class="ev-table">'
            f'<thead><tr><th>Legal action</th><th>Chips</th></tr></thead><tbody>{"".join(rows)}'
            f'</tbody></table>{p_fold}<div class="decision-line">AI decision <strong>{label}</strong></div>')


def strategy_panel(match: Match) -> None:
    opponent = match.opponent
    raises = opponent.responses[Action.RAISE]
    if opponent.mode == Mode.PROBABILITY:
        detail = f"Scouting hand {match.number} of {SCOUT_HANDS}"
    elif opponent.mode == Mode.RISK:
        detail = f"Frozen scouting estimates · {raises} raise responses recorded"
    else:
        detail = f"PyTorch fold model · {raises} raise responses"
    if match.decisions:
        body = decision_html(match.decisions[-1])
    else:
        message = ("The hand ended before the AI acted." if match.hand.result else
                   "The AI’s decision will appear after your opening move.")
        body = f'<div class="waiting">{message}</div>'
    st.html(f'<section class="panel strategy"><div class="eyebrow">AI strategy</div>'
            f'<h2><i class="signal"></i>{opponent.mode.value}</h2>'
            f'<div class="mode-detail">{detail}</div><div class="readout">{body}</div></section>')
    if len(match.decisions) > 1:
        with st.expander("Earlier AI decisions"):
            for d in reversed(match.decisions[:-1]):
                st.html(f'<div class="previous-decision">{decision_html(d)}</div>')


def event_text(event: Event) -> str:
    if event.seat is None:
        return f'{event.street.label} dealt <b>{" ".join(card_text(c) for c in event.cards)}</b>'
    you = event.seat == HUMAN
    name = "You" if you else "AI"
    if event.kind in ("small blind", "big blind"):
        verb = "post" if you else "posts"
        return f"{name} {verb} the {event.kind} <b>{event.cost}</b>"
    verbs = {Action.FOLD: ("fold", "folds"), Action.CHECK: ("check", "checks"),
             Action.CALL: ("call", "calls"), Action.BET: ("bet", "bets"),
             Action.RAISE: ("raise to", "raises to")}
    verb = verbs[Action(event.kind)][0 if you else 1]
    amount = event.total if event.kind == Action.RAISE else event.cost
    return f"{name} {verb}" + (f" <b>{amount}</b>" if amount else "")


def history_panel(hand: Hand) -> None:
    rows = []
    if hand.result is not None:
        title, _ = outcome(hand)
        rows.append(f'<li><span>Result</span><div>{escape(title)}</div></li>')
    for event in reversed(hand.history):
        rows.append(f'<li><span>{event.street.label}</span><div>{event_text(event)}</div></li>')
    st.html('<section class="panel history"><div class="history-heading"><h3>Hand history</h3>'
            '<span>Latest first</span></div><ol tabindex="0" aria-label="Hand history, latest first">'
            + "".join(rows) + '</ol></section>')


def submit_action(number: int, cursor: int, kind: Action) -> None:
    match = st.session_state.match
    if match.number == number and len(match.hand.history) == cursor and match.hand.turn == HUMAN:
        match.play(kind)


def deal_next(number: int) -> None:
    match = st.session_state.match
    if match.number == number and match.hand.result is not None:
        match.next_hand()


def controls(match: Match) -> None:
    hand = match.hand
    if hand.result is not None:
        title, detail = outcome(hand)
        st.html(f'<div class="action-heading"><h2>{title}</h2><span>{detail}</span></div>')
        rebuy = min(hand.stacks) == 0
        if rebuy:
            st.caption(f"Match complete. Both seats start the next match with {BUY_IN} chips. "
                       "The AI keeps its reads on your play.")
        st.button("Rebuy and deal next hand" if rebuy else "Deal next hand", type="primary",
                  key=f"deal_{match.number}", on_click=deal_next, args=(match.number,), width="stretch")
        return
    moves = hand.legal_moves()
    owed = max(hand.bets) - hand.bets[HUMAN]
    detail = (f'{owed} chip{"s" if owed != 1 else ""} to call' if owed else "You can check")
    st.html(f'<div class="action-heading"><h2>Your turn</h2><span>{detail}</span></div>')
    cursor = len(hand.history)
    with st.container(key="actions"):
        for col, move in zip(st.columns(len(moves), gap="small"), moves):
            with col:
                st.button(move.label, type="primary" if move.kind in (Action.CHECK, Action.CALL) else "secondary",
                          key=f"move_{match.number}_{cursor}_{move.kind.value}", width="stretch",
                          on_click=submit_action, args=(match.number, cursor, move.kind))


def rules() -> None:
    with st.expander("Table rules and AI settings"):
        st.markdown(f"""
**The table.** You and the AI start with {BUY_IN} chips each. The dealer posts the small blind
and acts first preflop. The big blind acts first after the flop. The button alternates each hand.
Bets and raises increase the current wager by 2 chips preflop and on the flop, and by 4 on the
turn and river. A shorter stack can go all-in for less. A matched all-in runs out the board.
The best five cards win. Tied hands split the pot.

**Probability.** The first {SCOUT_HANDS} hands use sampled showdown win odds. The AI bets or
raises at {ATTACK_AT:.0%} or higher. Otherwise it checks when possible, calls from {CALL_AT:.0%},
and folds below that threshold when facing a wager. Ties are reported separately.

**Risk/reward.** Beginning on hand {SCOUT_HANDS + 1}, the AI compares the expected net chips of
each legal move. It freezes your scouting fold rates separately for opening bets and raises.
With fewer than {MIN_SCOUT_RESPONSES} replies of a kind, it uses a {BASE_FOLD:.0%} baseline.
A fold earns zero additional chips. The search models a fold or call to aggression and a
showdown after a check or call, with further streets checked down.

**Adaptive.** After at least one risk/reward hand and {ADAPTIVE_RAISES} replies to AI raises,
the next hand switches to a PyTorch fold model. It learns from your calls, folds, and reraises
throughout this browser session. Only your replies to raises count toward the transition.
        """)


if "match" not in st.session_state:
    st.session_state.match = Match()
match = st.session_state.match
st.html(f'<header class="mast"><div class="brand"><span class="brand-mark" aria-hidden="true">♣</span>'
        f'<div><div class="eyebrow">Heads-up Texas Hold’em</div><h1>Adaptive Poker AI</h1></div></div>'
        f'<div class="blinds"><span>Blinds</span><strong>{SMALL_BLIND} / {BIG_BLIND}</strong></div></header>')
table_column, analysis_column = st.columns([1.65, 1], gap="large")
with table_column:
    st.html(table_html(match))
    controls(match)
with analysis_column:
    strategy_panel(match)
    history_panel(match.hand)
rules()
