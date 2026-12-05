from collections.abc import Callable
from io import BytesIO

import pytest
from PIL import Image


# Валидный тестовый пароль
@pytest.fixture
def password() -> str:
    return "ValidPass1!"


# Создание тестового PNG
@pytest.fixture
def make_png() -> Callable[[int, int], bytes]:
    def create(width: int, height: int) -> bytes:
        buffer = BytesIO()
        with Image.new("RGB", (width, height), "red") as image:
            image.save(buffer, format="PNG")
        return buffer.getvalue()

    return create
