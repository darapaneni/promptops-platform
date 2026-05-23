"""
PromptOps Platform — Main Streamlit Application
=================================================
Enterprise-grade Prompt Version Control, Testing, Evaluation & Monitoring.

Run with:  streamlit run app.py
"""

import streamlit as st
import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db import get_session, seed_demo_data
from db.models import init_db

# ── Page Config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="PromptOps Platform",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────

st.markdown("""
<style>
    /* ── Global ─────────────────────────────────── */
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=DM+Sans:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }
    code, pre, .stCode {
        font-family: 'JetBrains Mono', monospace !important;
    }

    /* ── Sidebar ────────────────────────────────── */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f0f1a 0%, #1a1a2e 100%);
    }
    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2,
    section[data-testid="stSidebar"] .stMarkdown h3,
    section[data-testid="stSidebar"] .stMarkdown p,
    section[data-testid="stSidebar"] .stMarkdown li,
    section[data-testid="stSidebar"] .stMarkdown label {
        color: #e0e0e0 !important;
    }

    /* ── Metric Cards ───────────────────────────── */
    div[data-testid="stMetric"] {
        background: linear-gradient(135deg, #1e1e2f 0%, #2a2a40 100%);
        border: 1px solid #3a3a5c;
        border-radius: 12px;
        padding: 16px 20px;
    }
    div[data-testid="stMetric"] label {
        color: #9ca3af !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #f0f0f0 !important;
    }

    /* ── Tabs ───────────────────────────────────── */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px 8px 0 0;
        padding: 8px 20px;
    }

    /* ── Dataframe ──────────────────────────────── */
    .stDataFrame { border-radius: 8px; overflow: hidden; }

    /* ── Buttons ────────────────────────────────── */
    .stButton > button {
        border-radius: 8px;
        font-weight: 600;
        transition: all 0.2s ease;
    }
    .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
    }

    /* ── Hide default menu ──────────────────────── */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    /* ── Logo area ──────────────────────────────── */
    .logo-text {
        font-size: 1.6rem;
        font-weight: 700;
        background: linear-gradient(135deg, #6366f1, #8b5cf6, #a78bfa);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 4px;
    }
    .logo-sub {
        font-size: 0.75rem;
        color: #6b7280;
        letter-spacing: 2px;
        text-transform: uppercase;
    }
</style>
""", unsafe_allow_html=True)


# ── Initialize DB ─────────────────────────────────────────────────────────────

@st.cache_resource
def init_database():
    engine, Session = init_db()
    session = Session()
    seed_demo_data(session)
    return Session


SessionFactory = init_database()


# ── Session State ─────────────────────────────────────────────────────────────

if "db_session" not in st.session_state:
    st.session_state.db_session = SessionFactory()
if "current_user" not in st.session_state:
    st.session_state.current_user = "demo-user-01"
if "api_key" not in st.session_state:
    st.session_state.api_key = os.getenv("OPENAI_API_KEY", "")


# ── Sidebar Navigation ───────────────────────────────────────────────────────

with st.sidebar:
    st.markdown('<div class="logo-text">⚡ PromptOps</div>', unsafe_allow_html=True)
    st.markdown('<div class="logo-sub">Prompt Engineering Platform</div>', unsafe_allow_html=True)
    st.markdown("---")

    page = st.radio(
        "Navigation",
        [
            "🏠 Dashboard",
            "📋 Prompt Registry",
            "✏️ Prompt Editor",
            "🔀 Version Comparison",
            "⚗️ A/B Testing Lab",
            "📊 Evaluation Dashboard",
            "📈 Monitoring",
            "🐙 GitHub History",
            "🚀 Deployment Console",
        ],
        label_visibility="collapsed",
    )

    st.markdown("---")

    # API Key input
    with st.expander("⚙️ Settings", expanded=False):
        api_key_input = st.text_input(
            "OpenAI API Key",
            value=st.session_state.api_key,
            type="password",
            help="Enter your OpenAI API key. Leave blank for simulation mode.",
        )
        if api_key_input != st.session_state.api_key:
            st.session_state.api_key = api_key_input

        if st.session_state.api_key:
            st.success("API key set ✓")
        else:
            st.info("Simulation mode — no API key")

    st.markdown("---")
    st.caption("v1.0.0 · PromptOps Platform")
    st.caption("Enterprise Prompt Engineering")


# ── Page Router ───────────────────────────────────────────────────────────────

if "Dashboard" in page:
    from frontend.pages.dashboard import render_dashboard
    render_dashboard(st.session_state.db_session)

elif "Prompt Registry" in page:
    from frontend.pages.prompt_registry import render_registry
    render_registry(st.session_state.db_session)

elif "Prompt Editor" in page:
    from frontend.pages.prompt_editor import render_editor
    render_editor(st.session_state.db_session, st.session_state.api_key)

elif "Version Comparison" in page:
    from frontend.pages.version_comparison import render
    render()

elif "A/B Testing" in page:
    from frontend.pages.ab_testing import render
    render()

elif "Evaluation" in page:
    from frontend.pages.evaluation_dashboard import render
    render()

elif "Monitoring" in page:
    from frontend.pages.monitoring_dashboard import render
    render()

elif "GitHub History" in page:
    from frontend.pages.github_history import render
    render()

elif "Deployment" in page:
    from frontend.pages.deployment_console import render
    render()
