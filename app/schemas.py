# app/schemas.py
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class TransactionCreate(BaseModel):
    date: datetime
    amount: float = Field(gt=0, description="Transaction amount, must be positive")
    name: Optional[str] = None
    merchant_tier: Optional[str] = None


class TransactionResponse(TransactionCreate):
    id: int
    fraud_score: Optional[float] = None
    is_high_risk: bool = False
    risk_level: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class FraudDetectRequest(BaseModel):
    transactions: list[TransactionCreate]
    threshold: float = Field(default=0.5, ge=0.0, le=1.0)


class FraudDetectResponse(BaseModel):
    results: list[dict]
    total: int
    flagged: int
    threshold: float


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
