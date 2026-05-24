# model/train_model.py
from pathlib import Path
import json
from datetime import datetime
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, roc_auc_score, classification_report,
    confusion_matrix, precision_recall_fscore_support,
)
import pickle
import numpy as np

# Paths
ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "transactions.csv"
MODEL_DIR = ROOT / "model"
MODEL_PATH = MODEL_DIR / "fraud_model.pkl"
METRICS_PATH = MODEL_DIR / "metrics.json"

TX_TYPE_MAP = {"online": 0, "in-store": 1, "mobile": 2}

if not DATA_PATH.exists():
    raise FileNotFoundError(f"CSV not found: {DATA_PATH}")

df = pd.read_csv(DATA_PATH)

# Ensure required columns exist
required = ["amount", "merchant_score", "label"]
if not all(c in df.columns for c in required):
    raise ValueError(f"Dataset must include columns: {required}")

# Encode if needed
if "transaction_type_encoded" not in df.columns:
    if "transaction_type" not in df.columns:
        raise ValueError("Dataset must include 'transaction_type' or 'transaction_type_encoded'.")
    df["transaction_type_encoded"] = df["transaction_type"].astype(str).str.lower().map(TX_TYPE_MAP)
    if df["transaction_type_encoded"].isna().any():
        bad = df.loc[df["transaction_type_encoded"].isna(), "transaction_type"].unique().tolist()
        raise ValueError(f"Unknown transaction_type values: {bad}. Expected one of {list(TX_TYPE_MAP)}.")

# Features / label
X = df[["amount", "merchant_score", "transaction_type_encoded"]]
y = df["label"].astype(int)

# Train/test split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# Train model
model = LogisticRegression(max_iter=1000, class_weight="balanced")
model.fit(X_train, y_train)

# Evaluate
y_pred = model.predict(X_test)
y_prob = model.predict_proba(X_test)[:, 1]

acc = float(accuracy_score(y_test, y_pred))
roc = float(roc_auc_score(y_test, y_prob))
cm = confusion_matrix(y_test, y_pred).tolist()
prec, rec, f1, _ = precision_recall_fscore_support(y_test, y_pred, labels=[0, 1], zero_division=0)

report = classification_report(y_test, y_pred, target_names=["Legit", "Fraud"])
print("Accuracy:", round(acc, 3))
print("ROC-AUC :", round(roc, 3))
print("\nClassification report:")
print(report)
print("Confusion matrix:\n", np.array(cm))

# Save model + metrics
MODEL_DIR.mkdir(parents=True, exist_ok=True)
with open(MODEL_PATH, "wb") as f:
    pickle.dump(model, f)

metrics = {
    "accuracy": round(acc, 3),
    "roc_auc": round(roc, 3),
    "confusion_matrix": cm,
    "legit_precision": round(float(prec[0]), 3),
    "legit_recall": round(float(rec[0]), 3),
    "legit_f1": round(float(f1[0]), 3),
    "fraud_precision": round(float(prec[1]), 3),
    "fraud_recall": round(float(rec[1]), 3),
    "fraud_f1": round(float(f1[1]), 3),
    "n_train": int(len(X_train)),
    "n_test": int(len(X_test)),
    "trained_at": datetime.utcnow().isoformat() + "Z",
}
with open(METRICS_PATH, "w", encoding="utf-8") as f:
    json.dump(metrics, f, indent=2)

print(f"Saved model to {MODEL_PATH}")
print(f"Saved metrics to {METRICS_PATH}")
