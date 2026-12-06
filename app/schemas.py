from datetime import datetime
from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    topic: str = Field(min_length=3, max_length=300)


class JobRead(BaseModel):
    id: int
    topic: str
    status: str
    created_at: datetime
    updated_at: datetime
    error: str | None = None
