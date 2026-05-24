# app/models.py
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String
from sqlalchemy.sql import func
from app.database import Base


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(DateTime, nullable=False)
    amount = Column(Float, nullable=False)
    name = Column(String, nullable=True)
    merchant_tier = Column(String, nullable=True)
    fraud_score = Column(Float, nullable=True)
    is_high_risk = Column(Boolean, default=False)
    risk_level = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
