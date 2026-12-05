import pytest


# Проверка выдачи списка пользователей со смещением
def test_list_users_with_offset(client, user, other_user):
    response = client.get("/users", params={"offset": 1, "limit": 1})

    assert response.status_code == 200
    assert [profile["id"] for profile in response.json()] == [other_user.id]


# Тест запроса списка с невалидным смещением или лимитом
@pytest.mark.parametrize("params", [{"offset": -1}, {"limit": 0}])
def test_list_users_invalid_pagination(client, params):
    assert client.get("/users", params=params).status_code == 422


# Проверка выдачи своего профиля по access токену
def test_get_current_user(client, user):
    response = client.get("/users/me", headers=user.headers)

    assert response.status_code == 200
    assert response.json()["id"] == user.id
    assert response.json()["login"] == user.login


# Тест запроса своего профиля без токена или с невалидным токеном
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Ivalid token"}])
def test_get_current_user_invalid_auth(client, headers):
    response = client.get("/users/me", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


# Проверка выдачи профиля по id
def test_get_user(client, user):
    response = client.get(f"/users/{user.id}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == user.id
    assert data["displayed_name"] == user.login
    # проверяем, что в выдачу не попал хэш пароля
    assert "password_hash" not in data


# Тест запроса профиля с невалидным или несуществующим id
@pytest.mark.parametrize(("user_id", "status"), [(0, 422), (999, 404)])
def test_get_user_invalid_id(client, user_id, status):
    assert client.get(f"/users/{user_id}").status_code == status


# Тест частичного обновления профиля
# Передаем None, чтобы очистить описание профиля
def test_patch_user_partial_update(client, user):
    url = f"/users/{user.id}"
    updated = client.patch(
        url,
        headers=user.headers,
        json={"first_name": "Mikhail", "about": "About"},
    )
    assert updated.status_code == 200

    response = client.patch(url, headers=user.headers, json={"about": None})

    assert response.status_code == 200
    assert response.json()["about"] is None
    assert response.json()["first_name"] == "Mikhail"
    assert response.json()["displayed_name"] == user.login
    assert client.get(url).json() == response.json()


# Параметризованный тест изменения профиля с невалидными полями
@pytest.mark.parametrize(
    "data",
    [{"displayed_name": None}, {"displayed_name": ""}, {"login": "new"}],
)
def test_patch_user_invalid_fields(client, user, data):
    response = client.patch(
        f"/users/{user.id}", headers=user.headers, json=data
    )

    assert response.status_code == 422


# Тест изменения и удаления чужого профиля другим пользователем
def test_patch_and_delete_other_user(client, user, other_user):
    url = f"/users/{other_user.id}"

    updated = client.patch(
        url, headers=user.headers, json={"displayed_name": "New name"}
    )
    deleted = client.delete(url, headers=user.headers)

    assert updated.status_code == deleted.status_code == 403
    assert client.get(url).json()["displayed_name"] == other_user.login


# Тест изменения и удаления профиля админом
def test_patch_and_delete_user_by_admin(client, user, admin):
    url = f"/users/{user.id}"
    updated = client.patch(
        url, headers=admin.headers, json={"displayed_name": "New name"}
    )
    assert updated.status_code == 200
    assert updated.json()["displayed_name"] == "New name"

    response = client.delete(url, headers=admin.headers)

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(url).status_code == 404


# Проверка удаления своего профиля вместе с постами и токенами
def test_delete_user_cascade(client, user, password, create_post):
    post = create_post(user, status="published")
    login = client.post(
        "/auth/login", json={"login": user.login, "password": password}
    )
    assert login.status_code == 200
    assert client.cookies["refresh_token"]

    response = client.delete(f"/users/{user.id}", headers=user.headers)

    assert response.status_code == 204

    assert client.get(f"/posts/{post['id']}").status_code == 404
    assert client.post("/auth/refresh").status_code == 401
    assert client.get("/users/me", headers=user.headers).status_code == 401
