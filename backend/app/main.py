from fastapi import FastAPI
from sqlalchemy import text

from app.database import engine, Base
from app.models.incident import Incident
from app.routes.incidents import router as incidents_router

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI Workplace Safety Monitoring API",
    description="API for workplace safety monitoring system",
    version="1.0.0"
)

app.include_router(incidents_router)


@app.get("/")
def root():
    return {
        "message": "AI Workplace Safety Monitoring API is running"
    }


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected"
        }

    except Exception:
        return {
            "status": "unhealthy",
            "database": "disconnected"
        }
