# app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.routes import health, transactions, fraud, plaid, sentiment


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="FinSight Pro API",
    description="Fraud detection and financial intelligence backend.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8501",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "null",  # file:// origin for opening HTML directly
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(transactions.router, prefix="/transactions")
app.include_router(fraud.router, prefix="/fraud")
app.include_router(sentiment.router)
app.include_router(plaid.router)
