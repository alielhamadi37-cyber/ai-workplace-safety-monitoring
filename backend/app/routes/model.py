from fastapi import APIRouter, Depends

from app.schemas.ai_monitoring import ModelHealthResponse, ModelInfoResponse
from app.services.inference_service import InferenceService, get_inference_service

router = APIRouter(prefix="/model", tags=["AI Model"])


@router.get("/info", response_model=ModelInfoResponse)
def get_model_info(
    inference_service: InferenceService = Depends(get_inference_service),
):
    return inference_service.get_model_info()


@router.get("/health", response_model=ModelHealthResponse)
def get_model_health(
    inference_service: InferenceService = Depends(get_inference_service),
):
    return inference_service.get_model_health()
