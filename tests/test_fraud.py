# tests/test_fraud.py
import pytest
import pandas as pd
import numpy as np
from unittest.mock import MagicMock, patch
from datetime import datetime


# --- Unit tests for fraud detection logic in the route layer ---

def _make_df(n=20, spike_indices=None):
    rng = np.random.default_rng(42)
    amounts = rng.normal(loc=60, scale=20, size=n).clip(1)
    if spike_indices:
        for i in spike_indices:
            amounts[i] = 5000.0
    dates = pd.date_range("2024-01-01", periods=n, freq="D")
    return pd.DataFrame({"date": dates, "amount": amounts.round(2), "name": "Merchant"})


def test_score_dataframe_columns():
    from app.routes.transactions import _score_dataframe
    df = _make_df(30)
    result = _score_dataframe(df)
    assert "fraud_score" in result.columns
    assert "is_high_risk" in result.columns
    assert "risk_level" in result.columns


def test_fraud_scores_between_zero_and_one():
    from app.routes.transactions import _score_dataframe
    df = _make_df(30)
    result = _score_dataframe(df)
    assert result["fraud_score"].between(0.0, 1.0).all()


def test_spike_gets_high_fraud_score():
    from app.routes.transactions import _score_dataframe
    df = _make_df(30, spike_indices=[5, 10])
    result = _score_dataframe(df, threshold=0.5)
    spike_scores = result.loc[[5, 10], "fraud_score"]
    non_spike_mean = result.drop(index=[5, 10])["fraud_score"].mean()
    assert spike_scores.mean() > non_spike_mean


def test_threshold_controls_flagging():
    from app.routes.transactions import _score_dataframe
    df = _make_df(50)
    low = _score_dataframe(df, threshold=0.1)
    high = _score_dataframe(df, threshold=0.9)
    assert low["is_high_risk"].sum() >= high["is_high_risk"].sum()


def test_risk_level_values():
    from app.routes.transactions import _score_dataframe
    df = _make_df(30)
    result = _score_dataframe(df)
    assert set(result["risk_level"].unique()).issubset({"High", "Medium", "Low"})


# --- Integration tests for POST /fraud/detect ---

@pytest.mark.asyncio
async def test_detect_fraud_endpoint(client):
    payload = {
        "transactions": [
            {"date": "2024-03-01T10:00:00", "amount": 45.00, "name": "Tesco"},
            {"date": "2024-03-02T11:00:00", "amount": 5000.00, "name": "Unknown"},
            {"date": "2024-03-03T12:00:00", "amount": 30.00, "name": "Costa"},
        ],
        "threshold": 0.5,
    }
    response = await client.post("/fraud/detect", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert "flagged" in body
    assert len(body["results"]) == 3
    for result in body["results"]:
        assert "fraud_score" in result
        assert "is_high_risk" in result


@pytest.mark.asyncio
async def test_detect_fraud_empty_list(client):
    payload = {"transactions": [], "threshold": 0.5}
    response = await client.post("/fraud/detect", json=payload)
    # An empty list cannot be scored - expect either 200 with 0 results or a validation error
    assert response.status_code in (200, 422)


@pytest.mark.asyncio
async def test_detect_fraud_threshold_bounds(client):
    payload = {
        "transactions": [{"date": "2024-03-01T10:00:00", "amount": 50.0}],
        "threshold": 1.5,  # out of range
    }
    response = await client.post("/fraud/detect", json=payload)
    assert response.status_code == 422
