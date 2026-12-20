from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, engine, get_db
from app.routes.auth import router as auth_router
from app.routes.events import router as events_router
from app.routes.incidents import router as incidents_router
from app.routes.model import router as model_router
from app.routes.processing import router as processing_router
from app.services.inference_service import InferenceService, get_inference_service


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    yield
    get_inference_service().shutdown()


settings = get_settings()

app = FastAPI(
    title="AI Workplace Safety Monitoring API",
    description="API for workplace safety monitoring, video processing, and human-reviewed PPE incident lifecycle",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(incidents_router)
app.include_router(model_router)
app.include_router(processing_router)
app.include_router(events_router)


@app.get("/")
def root():
    return {
        "message": "AI Workplace Safety Monitoring API is running",
        "version": "1.1.0",
    }


@app.get("/health")
def health(
    db: Session = Depends(get_db),
    inference_service: InferenceService = Depends(get_inference_service),
):
    model_health = inference_service.get_model_health()
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
            "inference_status": model_health.status,
            "real_inference_available": model_health.real_inference_available,
            "safety_policy": model_health.safety_policy.model_dump(),
        }

    except Exception:
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "inference_status": model_health.status,
            "real_inference_available": model_health.real_inference_available,
            "safety_policy": model_health.safety_policy.model_dump(),
        }
