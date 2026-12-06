from pydantic import BaseModel, Field


class GenerateRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=300)
    audience: str = Field(default="Türkiye'deki genel izleyici", max_length=200)
    target_seconds: int = Field(default=45, ge=15, le=180)


class RenderRequest(BaseModel):
    job_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=100)
    narration: str = Field(min_length=30, max_length=12000)
    scenes: list[str] = Field(min_length=1, max_length=30)
    aspect: str = "9:16"


class PublishRequest(BaseModel):
    path: str
    title: str = Field(min_length=3, max_length=100)
    description: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    privacy: str = "private"
    approved: bool = False
