from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

if TYPE_CHECKING:
    from app.models.post import Post


class PostImage(Base):
    __tablename__ = "post_image"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Сгенерированное имя файла, сами изображения храним на сервере
    storage_key: Mapped[str] = mapped_column(String, unique=True)
    # тип изображения
    content_type: Mapped[str] = mapped_column(String)
    size_bytes: Mapped[int] = mapped_column()
    # Порядковый номер для отображения к статье
    position: Mapped[int] = mapped_column(default=0, server_default="0")

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    # foreign keys
    post_id: Mapped[int] = mapped_column(
        ForeignKey("post.id", ondelete="CASCADE"),
        index=True,
    )

    # relationships для доступа к связанным объектам в Python
    post: Mapped["Post"] = relationship(
        back_populates="images",
    )
