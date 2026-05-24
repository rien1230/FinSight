# src/services/ai_engine.py
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

MODEL_PATH = Path(__file__).resolve().parents[2] / "model" / "fraud_model.joblib"
_SENTIMENT_MODEL_NAME = "mrm8488/distilroberta-finetuned-financial-news-sentiment-analysis"


class AIPoweredInsights:
    """
    - Fraud/Anomaly: IsolationForest on behavioural features. Model is persisted with joblib.
    - Sentiment: FinBERT-style classifier for financial text (loaded lazily on first use).

    Methods:
      - enhance_transactions(df, infer_hour=False)
      - detect_fraud(df)
      - apply_threshold(df, threshold=0.5)
      - analyze_sentiment(text)
      - simulate_roi(sentiment)
    """

    def __init__(self):
        # Determinism
        torch.manual_seed(42)
        np.random.seed(42)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False

        # ---- Anomaly / Fraud model ----
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        if MODEL_PATH.exists():
            saved = joblib.load(MODEL_PATH)
            self.scaler = saved["scaler"]
            self.fraud_model = saved["model"]
            self._fitted = True
        else:
            self.scaler = RobustScaler()
            self.fraud_model = IsolationForest(
                n_estimators=150, contamination="auto", random_state=42
            )
            self._fitted = False

        # Sentiment model loaded lazily — avoids slow startup
        self._tokenizer = None
        self._sentiment_model = None

    # ---------- Lazy sentiment model loading ----------
    def _load_sentiment_model(self) -> None:
        if self._tokenizer is None:
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            self._tokenizer = AutoTokenizer.from_pretrained(_SENTIMENT_MODEL_NAME)
            self._sentiment_model = AutoModelForSequenceClassification.from_pretrained(
                _SENTIMENT_MODEL_NAME
            )
            self._sentiment_model.eval()

    # ---------- Feature engineering ----------
    def enhance_transactions(self, df: pd.DataFrame, infer_hour: bool = False) -> pd.DataFrame:
        df = df.copy()
        for col in ("date", "timestamp"):
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")
                df["day_of_week"] = df[col].dt.dayofweek
                df["hour"] = df[col].dt.hour
                break

        if "hour" not in df.columns:
            if infer_hour:
                def _infer_hour(row):
                    base = f"{row.get('name', '')}-{str(row['date'].date())}"
                    return abs(hash(base)) % 24
                df["hour"] = df.apply(_infer_hour, axis=1)
            else:
                df["hour"] = 0

        return df.fillna({"amount": 0, "day_of_week": 0, "hour": 0})

    # ---------- Fraud / anomaly detection ----------
    def detect_fraud(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        for col in ("amount", "day_of_week", "hour"):
            if col not in df.columns:
                df[col] = 0
        X = df[["amount", "day_of_week", "hour"]].astype(float).fillna(0.0)

        if not self._fitted:
            Xs = self.scaler.fit_transform(X)
            self.fraud_model.fit(Xs)
            joblib.dump({"model": self.fraud_model, "scaler": self.scaler}, MODEL_PATH)
            self._fitted = True

        Xs = self.scaler.transform(X)
        scores = self.fraud_model.decision_function(Xs)

        s_min, s_max = float(scores.min()), float(scores.max())
        norm = (scores - s_min) / (s_max - s_min + 1e-9)
        df["fraud_score"] = (1.0 - norm).round(3)
        df["risk_score"] = scores
        df["is_high_risk"] = self.fraud_model.predict(Xs) == -1

        q25, q50 = np.quantile(scores, [0.25, 0.50])
        df["risk_level"] = np.select(
            [scores < q25, scores < q50],
            ["High", "Medium"],
            default="Low",
        )
        return df

    def apply_threshold(self, df: pd.DataFrame, threshold: float = 0.5) -> pd.DataFrame:
        df = df.copy()
        if "fraud_score" not in df.columns:
            if "risk_score" in df.columns:
                scores = df["risk_score"].to_numpy()
                s_min, s_max = float(scores.min()), float(scores.max())
                norm = (scores - s_min) / (s_max - s_min + 1e-9)
                df["fraud_score"] = (1.0 - norm).round(3)
            else:
                df["fraud_score"] = 0.0
        df["is_high_risk"] = df["fraud_score"] >= float(threshold)
        return df

    # ---------- Sentiment ----------
    def analyze_sentiment(self, text: str) -> dict:
        self._load_sentiment_model()
        clean = str(text).strip()[:512]
        inputs = self._tokenizer(
            clean,
            return_tensors="pt",
            truncation=True,
            max_length=512,
            padding="max_length",
            add_special_tokens=True,
        )
        with torch.inference_mode():
            outputs = self._sentiment_model(**inputs)
            probs = torch.nn.functional.softmax(outputs.logits, dim=-1)[0]
        idx = int(torch.argmax(probs))
        label = self._sentiment_model.config.id2label[idx].lower()
        return {
            "input_text": text,
            "label": label,
            "confidence": round(float(probs[idx].item()) * 100, 1),
        }

    # ---------- ROI simulator ----------
    @lru_cache(maxsize=32)
    def simulate_roi(self, sentiment: str) -> float:
        s = (sentiment or "").lower()
        rng = np.random.default_rng(42)
        if "positive" in s:
            return round(float(rng.uniform(5, 20)), 2)
        if "negative" in s:
            return round(float(rng.uniform(-20, -5)), 2)
        return round(float(rng.uniform(-2, 2)), 2)
