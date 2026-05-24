from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(tags=["sentiment"])

_ai = None


def _get_ai():
    global _ai
    if _ai is None:
        from src.services.ai_engine import AIPoweredInsights
        _ai = AIPoweredInsights()
    return _ai


class SentimentRequest(BaseModel):
    text: str


class SentimentResponse(BaseModel):
    label: str
    confidence: float
    roi: float
    input_text: str


@router.post("/sentiment/analyse", response_model=SentimentResponse)
async def analyse_sentiment(payload: SentimentRequest):
    if not payload.text.strip():
        raise HTTPException(status_code=422, detail="Text must not be empty.")
    try:
        ai = _get_ai()
        result = ai.analyze_sentiment(payload.text)
        roi = ai.simulate_roi(result["label"])
        return SentimentResponse(
            label=result["label"],
            confidence=result["confidence"],
            roi=roi,
            input_text=payload.text,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
