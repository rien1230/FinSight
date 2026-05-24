# app/routes/fraud.py
import numpy as np
import pandas as pd
from fastapi import APIRouter
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from app.schemas import FraudDetectRequest, FraudDetectResponse

router = APIRouter(tags=["fraud"])


def _detect(transactions: list[dict], threshold: float) -> list[dict]:
    df = pd.DataFrame(transactions)
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["day_of_week"] = df["date"].dt.dayofweek
    df["hour"] = df["date"].dt.hour

    for col in ("amount", "day_of_week", "hour"):
        if col not in df.columns:
            df[col] = 0

    X = df[["amount", "day_of_week", "hour"]].astype(float).fillna(0.0)

    scaler = RobustScaler()
    Xs = scaler.fit_transform(X)
    model = IsolationForest(n_estimators=150, contamination="auto", random_state=42)
    model.fit(Xs)

    scores = model.decision_function(Xs)
    s_min, s_max = float(scores.min()), float(scores.max())
    norm = (scores - s_min) / (s_max - s_min + 1e-9)

    df["fraud_score"] = (1.0 - norm).round(3)
    df["is_high_risk"] = df["fraud_score"] >= threshold
    q25, q50 = np.quantile(scores, [0.25, 0.50])
    df["risk_level"] = np.select(
        [scores < q25, scores < q50],
        ["High", "Medium"],
        default="Low",
    )

    # Drop internal feature columns before returning
    df = df.drop(columns=["day_of_week", "hour"], errors="ignore")
    return df.to_dict(orient="records")


@router.post("/detect", response_model=FraudDetectResponse)
async def detect_fraud(payload: FraudDetectRequest):
    raw = [t.model_dump() for t in payload.transactions]
    results = _detect(raw, threshold=payload.threshold)
    flagged = sum(1 for r in results if r.get("is_high_risk"))
    return FraudDetectResponse(
        results=results,
        total=len(results),
        flagged=flagged,
        threshold=payload.threshold,
    )
