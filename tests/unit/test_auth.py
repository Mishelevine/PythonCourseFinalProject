import pytest


# Параметризованный тест регистрации с границами длины логина
@pytest.mark.parametrize("login", ["a" * 4, "a" * 40])
def test_register_default_displayed_name(client, login, password):
    response = client.post(
        "/auth/register", json={"login": login, "password": password}
    )

    assert response.status_code == 201
    data = response.json()
    assert data == {
        "id": data["id"],
        "login": login,
        "displayed_name": login,
        "first_name": None,
        "last_name": None,
        "about": None,
    }


# Тест регистрации с заполненными полями профиля
def test_register_with_profile(client, password):
    profile = {
        "login": "mishelevine",
        "displayed_name": "Mikhail<3",
        "first_name": "Mikhal",
        "last_name": "Levin",
        "about": "About",
    }
    response = client.post(
        "/auth/register", json={**profile, "password": password}
    )

    assert response.status_code == 201
    assert response.json() == {"id": response.json()["id"], **profile}


# Тест регистрации с существующим логином
def test_register_duplicate_login(client, user, password):
    response = client.post(
        "/auth/register", json={"login": user.login, "password": password}
    )

    assert response.status_code == 409
    users = client.get("/users")
    assert users.status_code == 200
    assert [profile["id"] for profile in users.json()] == [user.id]


# Параметризованный тест регистрации с невалидными полями
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("login", "abc"),
        ("login", "a" * 41),
        ("password", "Aa1!aaa"),
        ("password", "Aa1!" + "a" * 125),
        ("password", "onlyletters"),
        ("displayed_name", ""),
        ("about", "a" * 1001),
    ],
)
def test_register_invalid_fields(client, password, field, value):
    data = {"login": "new_user", "password": password, field: value}

    response = client.post("/auth/register", json=data)

    assert response.status_code == 422
    assert any(
        error["loc"] == ["body", field] for error in response.json()["detail"]
    )
    assert client.get("/users").json() == []


# Проверка выдачи access и refresh токена при входе
def test_login_tokens(client, user, password):
    response = client.post(
        "/auth/login", json={"login": user.login, "password": password}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"

    # refresh токен храним в куки
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "path=/auth" in cookie
    assert "samesite=lax" in cookie
    assert response.cookies.get("refresh_token")

    headers = {"Authorization": f"Bearer {data['access_token']}"}
    assert client.get("/users/me", headers=headers).json()["id"] == user.id


# Тест входа с несуществующим логином или неверным паролем
def test_login_invalid_credentials(client, user, password):
    unknown_user = client.post(
        "/auth/login", json={"login": "missing_user", "password": password}
    )
    wrong_password = client.post(
        "/auth/login", json={"login": user.login, "password": "WrongPass1!"}
    )

    assert unknown_user.status_code == wrong_password.status_code == 401
    assert unknown_user.json() == wrong_password.json()
    assert not client.cookies


# Проверка выдачи access токена через форму Swagger
def test_token_swagger_form(client, user, password):
    response = client.post(
        "/auth/token", data={"username": user.login, "password": password}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert not client.cookies
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    assert client.get("/users/me", headers=headers).json()["id"] == user.id


# Тест запроса токена через форму с невалидными данными
@pytest.mark.parametrize("login", ["test_user", "a" * 41])
def test_token_invalid_credentials(client, user, login):
    response = client.post(
        "/auth/token", data={"username": login, "password": "WrongPass1!"}
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


# Тест обновления токенов и повторного запроса со старым refresh токеном
def test_refresh_token_rotation(client, user, password):
    login = client.post(
        "/auth/login", json={"login": user.login, "password": password}
    )
    assert login.status_code == 200
    old_token = client.cookies["refresh_token"]

    refreshed = client.post("/auth/refresh")

    assert refreshed.status_code == 200
    assert client.cookies["refresh_token"] != old_token
    headers = {
        "Authorization": f"Bearer {refreshed.json()['access_token']}",
    }
    assert client.get("/users/me", headers=headers).json()["id"] == user.id

    # Повторный запрос с использованным refresh
    reused = client.post(
        "/auth/refresh", headers={"Cookie": f"refresh_token={old_token}"}
    )
    assert reused.status_code == 401


# Тест обновления токенов без refresh токена
def test_refresh_without_cookie(client):
    response = client.post("/auth/refresh")

    assert response.status_code == 401


# Тест обновления токенов с просроченным refresh токеном
def test_refresh_expired_token(client, user, password, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "refresh_token_expire_days", -1)
    login = client.post(
        "/auth/login", json={"login": user.login, "password": password}
    )
    assert login.status_code == 200
    token = login.headers["set-cookie"].split(";", 1)[0]

    # Передаем просроченную куку вручную,
    # чтобы проверить срок токена в БД
    response = client.post("/auth/refresh", headers={"Cookie": token})

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired refresh token"


# Проверка удаления куки с refresh тоеном и отзыва токена при выходе
def test_logout_refresh_token(client, user, password):
    login = client.post(
        "/auth/login", json={"login": user.login, "password": password}
    )
    assert login.status_code == 200
    token = client.cookies["refresh_token"]

    response = client.post("/auth/logout")

    assert response.status_code == 204
    assert not client.cookies
    assert client.post("/auth/logout").status_code == 204
    # Отправляем старый токен вручную после удаления куки
    reused = client.post(
        "/auth/refresh", headers={"Cookie": f"refresh_token={token}"}
    )
    assert reused.status_code == 401


# Тест смены пароля и отзыва refresh токенов на всех устройствах
def test_change_password_refresh_tokens(client, user, password):
    login_data = {"login": user.login, "password": password}
    first_login = client.post("/auth/login", json=login_data)
    second_login = client.post("/auth/login", json=login_data)
    assert first_login.status_code == second_login.status_code == 200

    new_password = "NewPass2?"
    response = client.put(
        "/auth/password",
        json={"current_password": password, "new_password": new_password},
        headers=user.headers,
    )

    assert response.status_code == 204
    assert not client.cookies
    # После смены пароля старые refresh перестают работать
    for login in (first_login, second_login):
        token = login.cookies["refresh_token"]
        reused = client.post(
            "/auth/refresh", headers={"Cookie": f"refresh_token={token}"}
        )
        assert reused.status_code == 401
    assert client.post("/auth/login", json=login_data).status_code == 401
    login_data["password"] = new_password
    assert client.post("/auth/login", json=login_data).status_code == 200


# Параметризованный тест смены пароля
# с неверным текущим или невалидным новым паролем
@pytest.mark.parametrize(
    ("current_password", "new_password", "expected_status"),
    [
        ("WrongPass1!", "NewPass2?", 400),
        ("ValidPass1!", "onlyletters", 422),
    ],
)
def test_change_password_invalid_password(
    client, user, current_password, new_password, expected_status
):
    response = client.put(
        "/auth/password",
        json={
            "current_password": current_password,
            "new_password": new_password,
        },
        headers=user.headers,
    )

    assert response.status_code == expected_status
