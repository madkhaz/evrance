from datetime import datetime
from fastapi import APIRouter
from pydantic import BaseModel

from app.inference.demand_service import predict_demand, ingest_observation, retrain, retrain_full, compare_models

router = APIRouter(prefix="/ai", tags=["ai"])


class IngestPayload(BaseModel):
    region: str
    domain: str
    horodatage: datetime
    active_sessions: int


@router.get("/predict-demand")
def get_prediction(region: str, domain: str, model: str = "attention_full"):
    """model: 'attention_full' (default — best result: real demographics
    + weather + TOU), 'attention_demographic', 'attention', or 'plain'."""
    return predict_demand(region, domain, model_name=model)


@router.get("/compare-models")
def get_model_comparison():
    """
    Runs all four models on their real, held-out test sets and returns
    MAE/RMSE/R2 for each, plus a naive baseline for context. Press this
    in Swagger to reproduce the comparison table live — no separate
    script needed.
    """
    return compare_models()


@router.post("/ingest")
def post_ingest(payload: IngestPayload):
    """
    Manually push an authoritative demand COUNT for a given hour (bulk
    load / backfill use). For real app usage, this now happens
    automatically — every booked reservation calls record_real_activity()
    internally (see app/api/reservations.py), so you generally don't
    need to call this by hand unless importing external data.
    """
    return ingest_observation(payload.region, payload.domain,
                               payload.horodatage, payload.active_sessions)


@router.post("/retrain")
def post_retrain(epochs: int = 5):
    """
    Fine-tunes the PLAIN (12-feature) model on the current historized
    data. Kept for comparison purposes — the app does NOT use this
    model by default. Meant to be called on a schedule (e.g. nightly
    cron), not per-request.
    """
    return retrain(epochs=epochs)


@router.post("/retrain-full")
def post_retrain_full(epochs: int = 5):
    """
    Fine-tunes 'attention_full' — the model actually used by default
    in /ai/predict-demand and by the app — on the current historized
    data, INCLUDING real activity automatically recorded from actual
    app reservations since the last retrain. This is what makes the
    live model genuinely learn from new usage, not just the original
    historical dataset. Meant to be called on a schedule (e.g. nightly
    cron), not per-request.
    """
    return retrain_full(epochs=epochs)
