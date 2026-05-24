# app/routes/transactions.py
import io
import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy import select, delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from app.database import get_db
from app.models import Transaction
from app.schemas import TransactionCreate, TransactionResponse

router = APIRouter(tags=["transactions"])


def _score_dataframe(df: pd.DataFrame, threshold: float = 0.5) -> pd.DataFrame:
    """Run IsolationForest fraud scoring on a DataFrame."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for col in ("amount", "day_of_week", "hour"):
        if col not in df.columns:
            df[col] = df["date"].dt.dayofweek if col == "day_of_week" else 0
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
    return df


@router.get("/", response_model=list[TransactionResponse])
async def list_transactions(
    limit: int = 100,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Transaction).order_by(Transaction.date.desc()).limit(limit).offset(offset)
    )
    return result.scalars().all()


@router.post("/", response_model=TransactionResponse, status_code=201)
async def create_transaction(
    payload: TransactionCreate,
    db: AsyncSession = Depends(get_db),
):
    tx = Transaction(**payload.model_dump())
    db.add(tx)
    await db.commit()
    await db.refresh(tx)
    return tx


@router.post("/upload")
async def upload_transactions(
    file: UploadFile = File(...),
    threshold: float = 0.5,
):
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted.")

    contents = await file.read()
    try:
        df = pd.read_csv(io.StringIO(contents.decode("utf-8")))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}")

    if "amount" not in df.columns:
        raise HTTPException(status_code=422, detail="CSV must contain an 'amount' column.")

    if "date" not in df.columns:
        df["date"] = pd.Timestamp.now()

    scored = _score_dataframe(df, threshold=threshold)
    return {
        "results": scored.to_dict(orient="records"),
        "total": len(scored),
        "flagged": int(scored["is_high_risk"].sum()),
    }


@router.post("/import")
async def import_transactions(
    file: UploadFile = File(...),
    threshold: float = 0.5,
    db: AsyncSession = Depends(get_db),
):
    """Score a CSV and persist every row to the database."""
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted.")

    contents = await file.read()
    try:
        df = pd.read_csv(io.StringIO(contents.decode("utf-8")))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}")

    if "amount" not in df.columns:
        raise HTTPException(status_code=422, detail="CSV must contain an 'amount' column.")

    if "date" not in df.columns:
        df["date"] = pd.Timestamp.now()

    scored = _score_dataframe(df, threshold=threshold)

    rows = []
    for _, r in scored.iterrows():
        tx = Transaction(
            date=pd.to_datetime(r["date"], errors="coerce") or pd.Timestamp.now(),
            amount=float(r["amount"]),
            name=str(r["name"]) if "name" in r and pd.notna(r.get("name")) else None,
            merchant_tier=str(r["merchant_tier"]) if "merchant_tier" in r and pd.notna(r.get("merchant_tier")) else None,
            fraud_score=float(r["fraud_score"]),
            is_high_risk=bool(r["is_high_risk"]),
            risk_level=str(r["risk_level"]) if "risk_level" in r else None,
        )
        db.add(tx)
        rows.append(tx)

    await db.commit()
    return {
        "imported": len(rows),
        "flagged": int(scored["is_high_risk"].sum()),
        "message": f"Successfully imported and scored {len(rows)} transactions.",
    }


@router.delete("/clear", status_code=200)
async def clear_all_transactions(db: AsyncSession = Depends(get_db)):
    """Delete every transaction from the database."""
    await db.execute(sql_delete(Transaction))
    await db.commit()
    return {"message": "All transactions cleared."}


@router.delete("/{tx_id}", status_code=200)
async def delete_transaction(tx_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Transaction).where(Transaction.id == tx_id))
    tx = result.scalar_one_or_none()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    await db.delete(tx)
    await db.commit()
    return {"message": f"Transaction {tx_id} deleted."}
