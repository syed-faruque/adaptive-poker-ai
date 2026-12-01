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
    table = TableSession()
    demo_key = st.query_params.get("demo")
    if demo_key:
        table.dispatch({"op": "load_demo", "key": demo_key, "revision": table.revision})
    st.session_state.table = table


def on_command() -> None:
    table = st.session_state.table
    command = st.session_state.poker_table.command
    if table.dispatch(command):
        if command["op"] == "load_demo":
            st.query_params["demo"] = table.demo_key
        elif command["op"] == "return_game" and "demo" in st.query_params:
            del st.query_params["demo"]


render_table(data=st.session_state.table.view(), key="poker_table", on_command_change=on_command)
