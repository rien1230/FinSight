# src/ui/dashboard.py
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


def _merchant_col(df: pd.DataFrame) -> Optional[str]:
    for col in ("name", "merchant"):
        if col in df.columns:
            return col
    return None


def _ensure_datetime(df: pd.DataFrame) -> pd.DataFrame:
    if not pd.api.types.is_datetime64_any_dtype(df["date"]):
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
    return df


# ---------------------------------------------------------------------------
# Page 1 — Overview
# ---------------------------------------------------------------------------

def render_overview_page(df: pd.DataFrame, threshold: float) -> None:
    st.title("Overview")
    st.caption("A summary of transaction activity and anomaly detection across the selected period.")
    st.divider()

    if df is None or df.empty:
        st.info("No transactions loaded. Adjust the analysis period in the sidebar.")
        return

    df = _ensure_datetime(df.copy())
    mcol = _merchant_col(df)

    if "merchant_tier" not in df.columns:
        df["merchant_tier"] = pd.cut(
            df["amount"].astype(float),
            bins=[-1, 40, 250, np.inf],
            labels=["Standard", "Premium", "Enterprise"],
        )

    total_volume = float(df["amount"].sum())
    fraud_alerts = int(df["is_high_risk"].sum()) if "is_high_risk" in df.columns else 0
    merchant_count = int(df[mcol].nunique()) if mcol else 0
    alert_rate = (fraud_alerts / len(df) * 100) if len(df) else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Volume", f"£{total_volume:,.2f}")
    k2.metric("Transactions", f"{len(df):,}")
    k3.metric("Fraud Alerts", fraud_alerts)
    k4.metric("Alert Rate", f"{alert_rate:.1f}%")

    st.divider()

    # Daily volume + alerts (dual axis)
    st.subheader("Daily Transaction Volume")
    df["date_only"] = df["date"].dt.date
    daily = df.groupby("date_only").agg(
        total_amount=("amount", "sum"),
        alerts=("is_high_risk", "sum") if "is_high_risk" in df.columns else ("amount", "count"),
    ).reset_index()

    fig_vol = go.Figure()
    fig_vol.add_trace(go.Bar(
        x=daily["date_only"], y=daily["total_amount"],
        name="Volume (£)", marker_color="#4B8BBE", yaxis="y1",
    ))
    fig_vol.add_trace(go.Scatter(
        x=daily["date_only"], y=daily["alerts"],
        name="Alerts", mode="lines+markers",
        line=dict(color="#E05C5C", width=2), yaxis="y2",
    ))
    fig_vol.update_layout(
        yaxis=dict(title="Volume (£)"),
        yaxis2=dict(title="Alerts", overlaying="y", side="right", showgrid=False),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=20),
        hovermode="x unified",
    )
    st.plotly_chart(fig_vol, use_container_width=True)

    st.divider()

    # Anomaly scatter + score distribution side by side
    left, right = st.columns(2)

    with left:
        st.subheader("Transaction Anomalies")
        if {"date", "amount"}.issubset(df.columns):
            fig_sc = px.scatter(
                df,
                x="date",
                y="amount",
                color="is_high_risk" if "is_high_risk" in df.columns else None,
                hover_data=[mcol] if mcol else None,
                color_discrete_map={True: "#E05C5C", False: "#4B8BBE"},
                labels={"amount": "Amount (£)", "date": "Date", "is_high_risk": "Flagged"},
            )
            fig_sc.update_layout(margin=dict(t=10), showlegend=True)
            st.plotly_chart(fig_sc, use_container_width=True)

    with right:
        st.subheader("Fraud Score Distribution")
        if "fraud_score" in df.columns:
            fig_hist = px.histogram(
                df, x="fraud_score", nbins=30,
                color_discrete_sequence=["#4B8BBE"],
                labels={"fraud_score": "Fraud Score (0 = low risk, 1 = high risk)"},
            )
            fig_hist.add_vline(
                x=threshold, line_dash="dash", line_color="#E05C5C",
                annotation_text=f"Threshold ({threshold:.2f})",
                annotation_position="top right",
            )
            fig_hist.update_layout(margin=dict(t=10))
            st.plotly_chart(fig_hist, use_container_width=True)
        else:
            st.caption("Fraud scores not yet computed.")

    st.divider()

    # Spending by tier
    st.subheader("Spending by Merchant Tier")
    if {"merchant_tier", "amount"}.issubset(df.columns):
        fig_box = px.box(
            df, x="merchant_tier", y="amount",
            color="merchant_tier",
            color_discrete_sequence=["#4B8BBE", "#F0A500", "#E05C5C"],
            labels={"merchant_tier": "Tier", "amount": "Amount (£)"},
        )
        fig_box.update_layout(showlegend=False, margin=dict(t=10))
        st.plotly_chart(fig_box, use_container_width=True)

    with st.expander("View raw data"):
        st.dataframe(df.drop(columns=["date_only"], errors="ignore").reset_index(drop=True),
                     use_container_width=True)


# ---------------------------------------------------------------------------
# Page 2 — Fraud Lab
# ---------------------------------------------------------------------------

def render_fraud_lab_page(df: pd.DataFrame, threshold: float) -> None:
    st.title("Fraud Lab")
    st.caption("Detailed fraud detection analysis. Adjust the threshold in the sidebar to explore different operating points.")
    st.divider()

    if df is None or df.empty:
        st.info("No transactions loaded. Adjust the analysis period in the sidebar.")
        return

    df = _ensure_datetime(df.copy())

    if "fraud_score" not in df.columns and "risk_score" in df.columns:
        scores = df["risk_score"].to_numpy()
        s_min, s_max = float(scores.min()), float(scores.max())
        df["fraud_score"] = (1.0 - (scores - s_min) / (s_max - s_min + 1e-9)).round(3)

    if "fraud_score" in df.columns:
        df["is_flagged"] = df["fraud_score"] >= threshold
    elif "is_high_risk" in df.columns:
        df["is_flagged"] = df["is_high_risk"]
    else:
        df["is_flagged"] = False

    alerts = int(df["is_flagged"].sum())

    # Metrics row
    if "label" in df.columns:
        y_true = (df["label"] == 1).astype(int)
        y_pred = df["is_flagged"].astype(int)
        tp = int(((y_true == 1) & (y_pred == 1)).sum())
        fp = int(((y_true == 0) & (y_pred == 1)).sum())
        fn = int(((y_true == 1) & (y_pred == 0)).sum())
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall    = tp / (tp + fn) if (tp + fn) else 0.0
        f1        = (2 * precision * recall) / (precision + recall) if (precision + recall) else 0.0
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Alerts", alerts)
        m2.metric("Precision", f"{precision:.2f}")
        m3.metric("Recall", f"{recall:.2f}")
        m4.metric("F1 Score", f"{f1:.2f}")
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric("Alerts at Threshold", alerts)
        m2.metric("Threshold", f"{threshold:.2f}")
        m3.metric("Flagged Rate", f"{alerts / len(df) * 100:.1f}%")
        st.caption("Add a **label** column (1 = fraud, 0 = legit) to unlock precision, recall, and F1.")

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Risk vs Amount")
        if {"amount", "fraud_score"}.issubset(df.columns):
            mcol = _merchant_col(df)
            fig_sa = px.scatter(
                df, x="amount", y="fraud_score",
                color="is_flagged",
                hover_data=[mcol, "date"] if mcol else ["date"],
                color_discrete_map={True: "#E05C5C", False: "#4B8BBE"},
                labels={"amount": "Amount (£)", "fraud_score": "Fraud Score", "is_flagged": "Flagged"},
            )
            fig_sa.add_hline(
                y=threshold, line_dash="dash", line_color="#E05C5C",
                annotation_text=f"Threshold ({threshold:.2f})",
            )
            fig_sa.update_layout(margin=dict(t=10))
            st.plotly_chart(fig_sa, use_container_width=True)
        else:
            st.caption("Requires 'amount' and 'fraud_score' columns.")

    with right:
        st.subheader("Top Risky Merchants")
        mcol = _merchant_col(df)
        if mcol and {"is_flagged", "fraud_score", "amount"}.issubset(df.columns):
            agg = (
                df.groupby(mcol)
                  .agg(alerts=("is_flagged", "sum"),
                       avg_score=("fraud_score", "mean"),
                       volume=("amount", "sum"))
                  .reset_index()
                  .sort_values(["alerts", "avg_score"], ascending=[False, False])
                  .head(10)
            )
            fig_top = px.bar(
                agg, x="alerts", y=mcol, orientation="h",
                color="avg_score",
                color_continuous_scale=["#4B8BBE", "#E05C5C"],
                hover_data=["avg_score", "volume"],
                labels={"alerts": "Alerts", mcol: "Merchant", "avg_score": "Avg Score"},
            )
            fig_top.update_layout(margin=dict(t=10), coloraxis_showscale=False)
            st.plotly_chart(fig_top, use_container_width=True)
        else:
            st.caption("Include a 'name' or 'merchant' column to see this chart.")

    st.divider()

    st.subheader("Hourly Risk Heatmap")
    if "hour" in df.columns and "fraud_score" in df.columns:
        heat = df.copy()
        heat["date_only"] = heat["date"].dt.date
        pivot = (
            heat.pivot_table(index="hour", columns="date_only",
                             values="fraud_score", aggfunc="mean")
                .sort_index()
        )
        fig_hm = px.imshow(
            pivot, aspect="auto", origin="lower",
            color_continuous_scale="RdYlBu_r",
            labels={"x": "Date", "y": "Hour of Day", "color": "Avg Fraud Score"},
        )
        fig_hm.update_layout(margin=dict(t=10))
        st.plotly_chart(fig_hm, use_container_width=True)
    else:
        st.caption("Enable 'Infer time-of-day' in the sidebar to populate this chart.")

    st.divider()

    flagged_df = df[df["is_flagged"]].copy()
    col_dl, col_info = st.columns([2, 3])
    with col_dl:
        st.download_button(
            "Download flagged transactions (CSV)",
            data=flagged_df.to_csv(index=False).encode("utf-8"),
            file_name="flagged_transactions.csv",
            mime="text/csv",
        )
    with col_info:
        st.caption(f"{len(flagged_df)} flagged transaction(s) at threshold {threshold:.2f}.")

    with st.expander("View all transactions with scores"):
        st.dataframe(df.reset_index(drop=True), use_container_width=True)


# ---------------------------------------------------------------------------
# Page 3 — Transactions
# ---------------------------------------------------------------------------

def render_transactions_page(backend_url: str) -> None:
    st.title("Transactions")
    st.caption("View stored transactions from the backend, or upload a CSV to run live fraud scoring.")
    st.divider()

    tab_history, tab_upload = st.tabs(["Transaction History", "Upload & Score"])

    with tab_history:
        st.markdown("Fetches all stored transactions from the FastAPI backend.")
        if st.button("Load transactions"):
            import requests
            try:
                resp = requests.get(f"{backend_url}/transactions/", timeout=10)
                if resp.ok:
                    data = resp.json()
                    if data:
                        st.dataframe(pd.DataFrame(data), use_container_width=True)
                    else:
                        st.info("No transactions stored yet. Upload a CSV or POST to /transactions.")
                else:
                    st.error(f"Backend returned {resp.status_code}: {resp.text}")
            except requests.exceptions.RequestException as e:
                st.error(f"Could not reach backend at {backend_url}. Is it running?  ({e})")

    with tab_upload:
        st.markdown(
            "Upload a CSV with at least an **amount** column. "
            "The backend will run fraud scoring and return results."
        )
        uploaded = st.file_uploader("Choose a CSV file", type=["csv"])
        threshold = st.slider("Scoring threshold", 0.1, 0.9, 0.5, 0.01, key="upload_threshold")

        if uploaded:
            import requests
            with st.spinner("Sending to backend for fraud scoring..."):
                try:
                    files = {"file": ("transactions.csv", uploaded.getvalue(), "text/csv")}
                    resp = requests.post(
                        f"{backend_url}/transactions/upload",
                        files=files,
                        params={"threshold": threshold},
                        timeout=20,
                    )
                    if resp.ok:
                        body = resp.json()
                        results = body.get("results", [])
                        flagged = body.get("flagged", 0)
                        total = body.get("total", len(results))
                        st.success(f"Scored {total} transactions — {flagged} flagged at threshold {threshold:.2f}.")
                        if results:
                            st.dataframe(pd.DataFrame(results), use_container_width=True)
                    else:
                        st.error(f"Backend error {resp.status_code}: {resp.text}")
                except requests.exceptions.RequestException as e:
                    st.error(f"Could not reach backend. ({e})")


# ---------------------------------------------------------------------------
# Page 4 — Model Performance
# ---------------------------------------------------------------------------

def render_model_page() -> None:
    st.title("Model Performance")
    st.caption("Evaluation metrics from the last training run of the supervised fraud classifier.")
    st.divider()

    try:
        import json
        with open("model/metrics.json", "r", encoding="utf-8") as f:
            m = json.load(f)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Accuracy",  f"{m.get('accuracy', 0):.3f}")
        m2.metric("ROC-AUC",   f"{m.get('roc_auc', 0):.3f}")
        m3.metric("Fraud F1",  f"{m.get('fraud_f1', 0):.3f}")
        m4.metric("Legit F1",  f"{m.get('legit_f1', 0):.3f}")

        st.divider()
        st.markdown("#### Detailed breakdown")

        left, right = st.columns(2)
        with left:
            st.markdown("**Fraud class**")
            st.dataframe(pd.DataFrame({
                "Metric": ["Precision", "Recall", "F1"],
                "Value": [
                    f"{m.get('fraud_precision', 0):.3f}",
                    f"{m.get('fraud_recall', 0):.3f}",
                    f"{m.get('fraud_f1', 0):.3f}",
                ],
            }), use_container_width=True, hide_index=True)
        with right:
            st.markdown("**Legitimate class**")
            st.dataframe(pd.DataFrame({
                "Metric": ["Precision", "Recall", "F1"],
                "Value": [
                    f"{m.get('legit_precision', 0):.3f}",
                    f"{m.get('legit_recall', 0):.3f}",
                    f"{m.get('legit_f1', 0):.3f}",
                ],
            }), use_container_width=True, hide_index=True)

        cm = m.get("confusion_matrix")
        if cm:
            st.divider()
            st.markdown("#### Confusion matrix")
            cm_df = pd.DataFrame(cm, index=["Actual Legit", "Actual Fraud"],
                                 columns=["Predicted Legit", "Predicted Fraud"])
            fig_cm = px.imshow(
                cm_df, text_auto=True,
                color_continuous_scale="Blues",
                labels={"color": "Count"},
            )
            fig_cm.update_layout(margin=dict(t=10))
            st.plotly_chart(fig_cm, use_container_width=True)

        st.divider()
        st.caption(
            f"Trained on {m.get('n_train', '?')} samples | "
            f"Tested on {m.get('n_test', '?')} samples | "
            f"Run at {m.get('trained_at', 'unknown')}"
        )

    except FileNotFoundError:
        st.info(
            "No metrics found. Run the training script to generate them:\n\n"
            "```bash\npython model/train_model.py\n```"
        )
    except Exception as e:
        st.error(f"Could not load metrics: {e}")


# ---------------------------------------------------------------------------
# Page 5 — Sentiment Analysis
# ---------------------------------------------------------------------------

def render_sentiment_page(ai) -> None:
    st.title("Market Sentiment Analysis")
    st.caption(
        "Paste a financial news headline or paragraph. "
        "The model classifies sentiment and simulates a potential ROI adjustment."
    )
    st.divider()

    news_input = st.text_area(
        "Financial news or headline",
        placeholder="e.g. Apple reports record quarterly earnings driven by iPhone sales...",
        height=120,
    )

    if st.button("Analyse"):
        if not news_input.strip():
            st.warning("Please enter some text before running analysis.")
        else:
            with st.spinner("Analysing sentiment..."):
                result = ai.analyze_sentiment(news_input)
                roi = ai.simulate_roi(result["label"])

            st.divider()
            r1, r2, r3 = st.columns(3)
            r1.metric("Sentiment", result["label"].capitalize())
            r2.metric("Confidence", f"{result['confidence']}%")
            r3.metric("Simulated ROI Adjustment", f"{roi:+.2f}%")

            sentiment_colour = {
                "positive": "success",
                "negative": "error",
                "neutral": "info",
            }.get(result["label"], "info")

            getattr(st, sentiment_colour)(
                f"The model classified this text as **{result['label']}** "
                f"with {result['confidence']}% confidence. "
                f"A simulated portfolio adjustment of **{roi:+.2f}%** was computed."
            )

    st.divider()
    st.caption(
        "Model: distilroberta-finetuned-financial-news-sentiment-analysis. "
        "The ROI figure is a demonstration only and does not constitute financial advice."
    )
