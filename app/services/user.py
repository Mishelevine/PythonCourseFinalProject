from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post
from app.models.post_image import PostImage
from app.models.user import User
from app.schemas.user import UserUpdate
from app.services.post_image import delete_image_files


async def get_user_by_id(
    session: AsyncSession,
    user_id: int,
) -> User | None:
    return await session.get(User, user_id)


async def get_users(
    session: AsyncSession,
    offset: int,
    limit: int,
) -> Sequence[User]:
    statement = select(User).order_by(User.id).offset(offset).limit(limit)
    return (await session.scalars(statement)).all()


async def update_user(
    session: AsyncSession,
    user: User,
    data: UserUpdate,
) -> User:
    # Обновляем переданные поля
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)

    await session.commit()
    return user


async def delete_user(session: AsyncSession, user: User) -> None:
    # Для удаления файлов изобраений на сервере,
    # сначала получаем их ключи
    storage_keys = (
        await session.scalars(
            delete(PostImage)
            .where(
                PostImage.post_id.in_(
                    select(Post.id).where(Post.user_id == user.id)
                )
            )
            .returning(PostImage.storage_key)
        )
    ).all()
    await session.delete(user)
    await session.commit()
    await delete_image_files(storage_keys)
