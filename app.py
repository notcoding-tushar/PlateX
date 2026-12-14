"""Launch the shared PlateX workbench inside Streamlit."""

import atexit
import hashlib
import logging
import sys
from contextlib import ExitStack
from pathlib import Path

import httpx
import streamlit as st
import streamlit.components.v1 as components
from anyio.from_thread import start_blocking_portal

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
from api.main import app as analysis_api

st.set_page_config(
    page_title="PlateX · Pavement analysis workbench",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown("""
<style>
.stMainBlockContainer {max-width: 1320px; padding-top: 3.5rem;}
[data-testid="stSidebar"] {border-right: 1px solid #859bb333;}
[data-testid="stSidebar"] h1 {letter-spacing: -.04em; font-weight: 800;}
[data-testid="stMetric"] {border:1px solid #859bb34d; border-top:3px solid #148884;
  padding: .8rem 1rem; border-radius:.6rem;}
[data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; font-size:clamp(1.1rem,2vw,1.7rem);}
[data-testid="stForm"] {padding:1.25rem; border-color:#859bb34d;}
[data-testid="stPlotlyChart"] {overflow:hidden; border-radius:.65rem; border:1px solid #859bb333;}
[data-testid="stBaseButton-primaryFormSubmit"],[data-testid="stBaseButton-primary"] {
  background:#066e70; color:white; border-color:#066e70;}
@media(max-width:650px) {
  .stMainBlockContainer {padding-left:1rem; padding-right:1rem;}
  [data-testid="stForm"] {padding:.7rem;}
}
</style>""",unsafe_allow_html=True)
st.sidebar.title("PlateX")
st.sidebar.caption("Plate and pavement analysis")
view = st.sidebar.radio("Interface", ["Interactive analysis", "React workbench"])
if view == "Interactive analysis":
    from streamlit_forms import render_forms

    render_forms()
    st.stop()

st.markdown(
    """
<style>
.stMainBlockContainer {max-width: 1520px; padding: 3.5rem 0 0;}
</style>
""",
    unsafe_allow_html=True,
)
workbench_dir = ROOT / "streamlit_workbench"
# The HTML entry point names the hashed JS and CSS bundles. Give it a new
# component URL when those references change, including on Community Cloud.
build_id = hashlib.sha256((workbench_dir / "index.html").read_bytes()).hexdigest()[:12]
workbench = components.declare_component(
    f"platex_workbench_{build_id}", path=str(workbench_dir)
)

# Only the same local routes exposed by the React client may be requested.
GET = {
    "irc/options",
    "irc/climate-options",
    "irc/flexible/catalogue-options",
    "validation?hygrothermal=true",
    "validation?hygrothermal=false",
    "validation/h2-refinement",
}
POST = {
    "validation/suite",
    "solve",
    "solve-sweep",
    "irc/preview-loads",
    "irc/check",
    "irc/rigid",
    "irc/flexible",
    "irc/climate-temperature",
    "irc/compliance",
    "irc/flexible/layered-elastic",
}


@st.cache_resource
def local_client():
    # Keep one in-process ASGI portal and event loop across component requests.
    stack = ExitStack()
    portal = stack.enter_context(start_blocking_portal())
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=analysis_api),
                               base_url="http://platex.local")
    stack.callback(portal.call, client.aclose)
    atexit.register(stack.close)
    return portal, client


def dispatch(message):
    path = message["path"]
    portal, client = local_client()
    if path in GET:
        response = portal.call(client.get, "/api/" + path)
    elif path in POST:
        response = portal.call(lambda: client.post("/api/" + path, json=message["body"]))
    else:
        raise ValueError("Unknown workbench action.")
    payload = response.json()
    if response.is_error:
        detail = payload.get("detail", response.reason_phrase)
        if isinstance(detail, list):
            detail = "; ".join(
                f"{'.'.join(map(str, item['loc'][1:]))}: {item['msg']}"
                for item in detail
            )
        raise ValueError(detail)
    return payload


def respond():
    message = st.session_state.get("workbench")
    if not isinstance(message, dict) or message.get("id") == st.session_state.get(
        "workbench_reply", {}
    ).get("id"):
        return
    try:
        reply = {"id": message["id"], "result": dispatch(message)}
    except Exception as exc:
        logging.getLogger(__name__).exception("Workbench request failed")
        error = (
            str(exc)
            if isinstance(exc, (ValueError, RuntimeError, ArithmeticError, KeyError))
            else ("The analysis failed unexpectedly. Check the server logs and retry.")
        )
        reply = {"id": message.get("id"), "error": error}
    st.session_state.workbench_reply = reply


@st.fragment
def render_workbench():
    workbench(
        reply=st.session_state.get("workbench_reply", {}),
        key="workbench",
        on_change=respond,
    )


render_workbench()
