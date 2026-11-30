from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    event_id: str = Field(min_length=1, max_length=100)
    camera_id: str = Field(min_length=1, max_length=50)
    worker_track_id: Optional[int] = None

    violation_type: Literal["NO_HELMET", "NO_VEST"]
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    duration_seconds: float = Field(ge=0)

    timestamp: Optional[datetime] = None
    image_path: Optional[str] = Field(default=None, max_length=255)


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str
    camera_id: str
    worker_track_id: Optional[int]
    violation_type: str
    confidence: Optional[float]
    duration_seconds: float
    timestamp: datetime
    image_path: Optional[str]
