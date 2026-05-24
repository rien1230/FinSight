# app.py
from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

from src.services.plaid_client import PlatinumPlaid
from src.services.ai_engine import AIPoweredInsights
from src.ui.dashboard import (
    render_overview_page,
    render_fraud_lab_page,
    render_transactions_page,
    render_model_page,
    render_sentiment_page,
)

load_dotenv()

st.set_page_config(
    page_title="FinSight Pro",
    layout="wide",
    initial_sidebar_state="expanded",
)

BACKEND = "http://127.0.0.1:8000"

PAGES = [
    "Overview",
    "Fraud Lab",
    "Transactions",
    "Model Performance",
    "Sentiment Analysis",
]


@st.cache_resource
def initialize_services():
    return PlatinumPlaid(), AIPoweredInsights()


def sidebar_controls() -> tuple:
    st.sidebar.markdown("## FinSight Pro")
    st.sidebar.caption("AI-Powered Finance Intelligence")
    st.sidebar.divider()

    st.sidebar.markdown("**Navigation**")
    page = st.sidebar.radio("", PAGES, label_visibility="collapsed")
    st.sidebar.divider()

    st.sidebar.markdown("**Controls**")
    analysis_days = st.sidebar.slider("Analysis Period (Days)", 30, 365, 90)
    threshold = st.sidebar.slider("Fraud Threshold", 0.1, 0.9, 0.50, 0.01,
                                  help="Transactions with a fraud score at or above this value are flagged.")
    infer_hours = st.sidebar.checkbox("Infer time-of-day", value=True,
                                      help="Derives an hour-of-day feature from the date and merchant name.")
    st.sidebar.divider()

    st.sidebar.markdown("**Backend**")
    import requests
    try:
        resp = requests.get(f"{BACKEND}/health", timeout=2)
        if resp.ok:
            st.sidebar.success("API connected")
        else:
            st.sidebar.warning("API reachable but unhealthy")
    except Exception:
        st.sidebar.error("API offline")
    st.sidebar.caption(f"`{BACKEND}`")

    return page, analysis_days, threshold, infer_hours


def main() -> None:
    page, analysis_days, threshold, infer_hours = sidebar_controls()

    # Sentiment page does not need transaction data
    if page == "Sentiment Analysis":
        _, ai = initialize_services()
        render_sentiment_page(ai)
        return

    # Model Performance page does not need transaction data
    if page == "Model Performance":
        render_model_page()
        return

    # Transactions page does not need local data
    if page == "Transactions":
        render_transactions_page(BACKEND)
        return

    # Remaining pages need processed transaction data
    plaid, ai = initialize_services()

    with st.spinner("Loading transaction data..."):
        raw = plaid.get_transactions(analysis_days)
        enhanced = ai.enhance_transactions(raw, infer_hour=infer_hours)

    if enhanced.empty:
        st.warning("No transactions returned. Try increasing the analysis period.")
        return

    with st.spinner("Running anomaly detection..."):
        detected = ai.detect_fraud(enhanced)
        data = ai.apply_threshold(detected, threshold=threshold)

    if page == "Overview":
        render_overview_page(data, threshold)
    elif page == "Fraud Lab":
        render_fraud_lab_page(data, threshold)


if __name__ == "__main__":
    main()
