from pathlib import Path

import streamlit as st

from poker.table import TableSession

ROOT = Path(__file__).resolve().parent
UI = ROOT / "ui"
st.set_page_config(page_title="Adaptive Poker AI", page_icon="♣", layout="wide")

# The table occupies its own responsive surface inside Streamlit's app shell.
icons = (UI / "icons.css").read_text(encoding="utf-8")
st.html("<style>" + icons.split(".bi {", 1)[0] + """
    [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"] { display: none; }
    [data-testid="stMainBlockContainer"] { max-width: none; padding: 0; }
    [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 0; }
    html, body, [data-testid="stAppViewContainer"] { background: #201f20; }
</style>""")

render_table = st.components.v2.component(
    "holdem_table",
    html=(UI / "table.html").read_text(encoding="utf-8"),
    css=icons + (ROOT / "table.css").read_text(encoding="utf-8"),
    js=(UI / "table.js").read_text(encoding="utf-8"),
)

if "table" not in st.session_state:
    st.session_state.table = TableSession()


def on_command() -> None:
    st.session_state.table.dispatch(st.session_state.poker_table.command)


render_table(data=st.session_state.table.view(), key="poker_table", on_command_change=on_command)
