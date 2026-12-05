from collections.abc import Iterator
from os import environ
from pathlib import Path
from subprocess import run
from uuid import uuid4

import httpx
import pytest


# Запускаем специальный compose для e2e
@pytest.fixture
def e2e_client(request: pytest.FixtureRequest) -> Iterator[httpx.Client]:
    if environ.get("RUN_E2E") != "1":
        pytest.skip("Для запуска E2E задайте флаг RUN_E2E=1")

    root = Path(__file__).resolve().parents[2]
    command = [
        "docker",
        "compose",
        "-f",
        "docker-compose.yaml",
        "-f",
        "tests/e2e/compose.yaml",
        "-p",
        f"blog-e2e-{uuid4().hex}",
    ]

    def compose(*args: str, timeout: int = 60) -> str:
        result = run(
            [*command, *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            pytest.fail(
                f"Docker Compose {' '.join(args)}\n"
                f"{result.stdout}{result.stderr}",
                pytrace=False,
            )
        return result.stdout.strip()

    # Проверяем доступ к docker
    compose("ps", "--quiet")

    # После заверншения e2e удалям тома и контейнеры
    request.addfinalizer(
        lambda: compose("down", "--volumes", "--rmi", "local")
    )
    compose(
        "up", "--build", "--wait", "--wait-timeout", "60", "api", timeout=600
    )
    address = compose("port", "api", "8000")

    # Поднимаем e2e клиент
    with httpx.Client(
        base_url=f"http://{address}", timeout=10, trust_env=False
    ) as client:
        yield client
