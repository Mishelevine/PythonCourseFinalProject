import logging
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from anyio import CapacityLimiter, to_thread
from sqlalchemy import func, insert, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.post import Post
from app.models.post_image import PostImage
from app.services.image_processing import prepare_post_image

logger = logging.getLogger(__name__)

# Одновременно декодируем одно изображение на процесс приложения
image_processing_limiter = CapacityLimiter(1)


class ImageLimitExceededError(Exception):
    pass


async def get_post_images(
    session: AsyncSession, post_id: int
) -> Sequence[PostImage]:
    statement = (
        select(PostImage)
        .where(PostImage.post_id == post_id)
        .order_by(PostImage.position, PostImage.id)
    )
    return (await session.scalars(statement)).all()


async def get_post_image_by_id(
    session: AsyncSession, post_id: int, image_id: int
) -> PostImage | None:
    return await session.scalar(
        select(PostImage).where(
            PostImage.post_id == post_id, PostImage.id == image_id
        )
    )


def get_image_path(storage_key: str) -> Path:
    directory = settings.post_images_dir.resolve()
    path = (directory / storage_key).resolve()
    if path.parent != directory:
        raise ValueError("Invalid image storage key")
    return path


def write_image_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Не перезаписываем существующий файл
    with path.open("xb") as file:
        try:
            file.write(data)
        except BaseException:
            path.unlink(missing_ok=True)
            raise


async def delete_image_files(storage_keys: Iterable[str]) -> None:
    for storage_key in storage_keys:
        try:
            await to_thread.run_sync(
                lambda key=storage_key: get_image_path(key).unlink(
                    missing_ok=True
                )
            )
        except OSError:
            logger.exception("Could not delete image file %s", storage_key)


async def create_post_image(
    session: AsyncSession, post: Post, data: bytes
) -> PostImage:
    image_data = await to_thread.run_sync(
        prepare_post_image, data, limiter=image_processing_limiter
    )
    storage_key = f"{uuid4().hex}.webp"
    path = get_image_path(storage_key)

    count = (
        select(func.count(PostImage.id))
        .where(PostImage.post_id == post.id)
        .scalar_subquery()
    )
    position = (
        select(func.coalesce(func.max(PostImage.position), -1) + 1)
        .where(PostImage.post_id == post.id)
        .scalar_subquery()
    )
    # Лимит проверяем при вставке,
    # чтобы параллельные загрузки его не обошли
    statement = (
        insert(PostImage)
        .from_select(
            [
                "post_id",
                "storage_key",
                "content_type",
                "size_bytes",
                "position",
                "created_at",
            ],
            select(
                literal(post.id),
                literal(storage_key),
                literal("image/webp"),
                literal(len(image_data)),
                position,
                literal(datetime.now(UTC).replace(tzinfo=None)),
            ).where(count < settings.max_images_per_post),
        )
        .returning(PostImage)
    )
    file_written = False
    try:
        image = await session.scalar(statement)
        if image is None:
            raise ImageLimitExceededError("Post image limit exceeded")
        await to_thread.run_sync(write_image_file, path, image_data)
        file_written = True
        await session.commit()
    except BaseException:
        await session.rollback()
        if file_written:
            await delete_image_files([storage_key])
        raise
    return image


async def delete_post_image(session: AsyncSession, image: PostImage) -> None:
    storage_key = image.storage_key
    await session.delete(image)
    await session.commit()
    await delete_image_files([storage_key])
