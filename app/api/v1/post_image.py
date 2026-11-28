from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_deletable_post,
    get_editable_post,
    get_readable_post,
    get_session,
)
from app.core.config import settings
from app.models.post import Post
from app.schemas.post_image import PostImageResponse
from app.services.image_processing import (
    ImageTooLargeError,
    InvalidImageError,
)
from app.services.post_image import (
    ImageLimitExceededError,
    create_post_image,
    delete_post_image,
    get_image_path,
    get_post_image_by_id,
    get_post_images,
)

router = APIRouter(prefix="/posts/{post_id}/images", tags=["post-images"])


@router.post(
    "",
    status_code=201,
    response_model=PostImageResponse,
    summary="Загрузка фотографии к посту",
    # Максимальный размер тела запроса
    # Фото + Заголовки
    max_body_size=settings.max_image_size_bytes + 64 * 1024,
    # 1 файл на запрос
    form_limits={"max_files": 1, "max_fields": 0},
)
async def upload_image(
    session: Annotated[AsyncSession, Depends(get_session)],
    post: Annotated[Post, Depends(get_editable_post)],
    file: Annotated[UploadFile, File()],
):
    try:
        data = await file.read(settings.max_image_size_bytes + 1)
        return await create_post_image(session, post, data)
    except ImageTooLargeError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except InvalidImageError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ImageLimitExceededError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    finally:
        await file.close()


@router.get(
    "",
    response_model=list[PostImageResponse],
    summary="Получение списка фотографий поста",
)
async def list_images(
    session: Annotated[AsyncSession, Depends(get_session)],
    post: Annotated[Post, Depends(get_readable_post)],
):
    return await get_post_images(session, post.id)


@router.get(
    "/{image_id}",
    response_class=FileResponse,
    responses={200: {"content": {"image/webp": {}}}},
    summary="Получение файла фотографии поста",
)
async def get_image(
    session: Annotated[AsyncSession, Depends(get_session)],
    post: Annotated[Post, Depends(get_readable_post)],
    image_id: Annotated[int, Path(gt=0)],
):
    image = await get_post_image_by_id(session, post.id, image_id)
    if image is None:
        raise HTTPException(status_code=404, detail="Image not found")
    path = get_image_path(image.storage_key)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Image file not found")
    return FileResponse(
        path,
        media_type=image.content_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/{image_id}",
    status_code=204,
    summary="Удаление фотографии поста",
)
async def remove_image(
    session: Annotated[AsyncSession, Depends(get_session)],
    post: Annotated[Post, Depends(get_deletable_post)],
    image_id: Annotated[int, Path(gt=0)],
):
    image = await get_post_image_by_id(session, post.id, image_id)
    if image is None:
        raise HTTPException(status_code=404, detail="Image not found")
    await delete_post_image(session, image)
