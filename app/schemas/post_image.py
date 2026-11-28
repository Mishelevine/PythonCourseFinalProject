from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field


class PostImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    post_id: int = Field(exclude=True)
    content_type: str
    size_bytes: int
    position: int
    created_at: datetime

    @computed_field
    @property
    def url(self) -> str:
        return f"/posts/{self.post_id}/images/{self.id}"
