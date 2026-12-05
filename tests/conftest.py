from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import connect

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


@dataclass
class ApiUser:
    id: int
    login: str
    headers: dict[str, str]


# Фикстура инициализации FastApi приложения
@pytest.fixture(scope="session")
def test_app(
    tmp_path_factory: pytest.TempPathFactory,
) -> FastAPI:
    # создание временной директории для тестового бд и изображений
    directory = tmp_path_factory.mktemp("app")

    # Настройка переменных окружения для проведения тестов
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("SECRET_KEY", "pytest-key-used-only-for-api-tests")
        monkeypatch.setenv("DB_PATH", str(directory / "app.db"))
        monkeypatch.setenv("POST_IMAGES_DIR", str(directory / "images"))
        monkeypatch.setenv("COOKIE_SECURE", "true")
        monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
        monkeypatch.setenv("REFRESH_TOKEN_EXPIRE_DAYS", "30")

        from app.main import app

    return app


# Путь к БД для тестов в временной директории
@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "test.db"


# Путь к изображениям для тестов в временной директории
@pytest.fixture
def images_dir(
    test_app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    from app.core.config import settings

    directory = tmp_path / "images"
    monkeypatch.setattr(settings, "post_images_dir", directory)
    return directory


async def create_tables(engine: AsyncEngine) -> None:
    from app.db.database import Base

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


# Подмена зависимости, чтобы не получать сессию настоящей БД
def override_session(
    test_app: FastAPI,
    engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.deps import get_session

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def get_test_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    monkeypatch.setitem(
        test_app.dependency_overrides, get_session, get_test_session
    )


# Настройка БД и тестового клиента для использования в тестах
@pytest.fixture
def client(
    test_app: FastAPI,
    database_path: Path,
    images_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    from app.db.database import enable_sqlite_foreign_keys

    # Для каждого теста создаем отдельную базу
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    event.listen(engine.sync_engine, "connect", enable_sqlite_foreign_keys)
    override_session(test_app, engine, monkeypatch)

    # Запускаем тестовый клиент
    with TestClient(test_app, base_url="https://testserver") as test_client:
        portal = test_client.portal
        assert portal is not None
        try:
            # Инициализируем все таблицы БД
            portal.call(create_tables, engine)
            # Используем БД в тесте
            yield test_client
        finally:
            # Закрываем соединение с БД
            portal.call(engine.dispose)


# Валидный тестовый пароль
@pytest.fixture
def password() -> str:
    return "ValidPass1!"


# Фикстура для создания пользователя перед выполенеием теста
@pytest.fixture
def create_user(
    client: TestClient, database_path: Path, password: str
) -> Callable[..., ApiUser]:
    from app.core.security import create_access_token

    def create(login: str, *, is_admin: bool = False) -> ApiUser:
        response = client.post(
            "/auth/register", json={"login": login, "password": password}
        )
        assert response.status_code == 201, response.text
        user_id = response.json()["id"]

        # Задаем роль администратора через БД
        if is_admin:
            with closing(connect(database_path)) as connection, connection:
                connection.execute(
                    "UPDATE user SET user_role = 'admin' WHERE id = ?",
                    (user_id,),
                )

        token = create_access_token(user_id)
        return ApiUser(user_id, login, {"Authorization": f"Bearer {token}"})

    return create


# Фикстуры для получения трех видов пользователей для тестов
@pytest.fixture
def user(create_user: Callable[..., ApiUser]) -> ApiUser:
    return create_user("test_user")


@pytest.fixture
def other_user(create_user: Callable[..., ApiUser]) -> ApiUser:
    return create_user("other_user")


@pytest.fixture
def admin(create_user: Callable[..., ApiUser]) -> ApiUser:
    return create_user("test_admin", is_admin=True)


# Фиктура создания поста для теста
@pytest.fixture
def create_post(client: TestClient) -> Callable[..., dict]:
    def create(author: ApiUser, **fields) -> dict:
        data = {"title": "Новый пост", "content_text": "Текст поста", **fields}
        response = client.post("/posts", json=data, headers=author.headers)
        assert response.status_code == 201, response.text
        return response.json()

    return create


# Фиктура создания категории для теста
@pytest.fixture
def create_category(
    client: TestClient, admin: ApiUser
) -> Callable[[str], dict]:
    def create(name: str) -> dict:
        response = client.post(
            "/post-categories",
            json={"category_name": name},
            headers=admin.headers,
        )
        assert response.status_code == 201, response.text
        return response.json()

    return create
