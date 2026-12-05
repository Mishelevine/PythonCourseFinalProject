import pytest


# Проверка выдачи категорий со смещением
# create_category - фикстура
def test_list_categories_with_offset(client, create_category):
    create_category("Sports")
    second = create_category("Games")

    # Получаем вторую категорию со смещением 1
    response = client.get("/post-categories", params={"offset": 1, "limit": 1})

    assert response.status_code == 200
    assert response.json() == [second]


# Проверка выдачи категории по id
def test_get_category(client, create_category):
    category = create_category("Games")
    response = client.get(f"/post-categories/{category['id']}")

    assert response.status_code == 200
    assert response.json() == category
    # Проверка ошибки при невалидном id
    assert client.get("/post-categories/999").status_code == 404


# Параметризованный тест для проверки создания категории
# с <= пороговой длины названия
@pytest.mark.parametrize("name", ["a", "a" * 30])
def test_create_category_lengths(create_category, name):
    category = create_category(name)

    assert category["category_name"] == name


# Создание категории с длиной названия > допустимого
@pytest.mark.parametrize("name", ["", "a" * 31])
def test_create_category_too_long_name(client, admin, name):
    response = client.post(
        "/post-categories", json={"category_name": name}, headers=admin.headers
    )

    assert response.status_code == 422


# Тест создания категории с существующим названием
def test_create_category_duplicate_name(client, admin, create_category):
    category = create_category("Sports")
    response = client.post(
        "/post-categories",
        json={"category_name": category["category_name"]},
        headers=admin.headers,
    )

    assert response.status_code == 409
    assert client.get("/post-categories").json() == [category]


# Тест запроса Patch с изменением названия категории
def test_patch_category_name(client, admin, create_category):
    category = create_category("Sports")
    url = f"/post-categories/{category['id']}"

    response = client.patch(
        url, json={"category_name": "Python"}, headers=admin.headers
    )

    assert response.status_code == 200
    assert response.json() == {"id": category["id"], "category_name": "Python"}
    assert client.get(url).json() == response.json()


# Тест запроса Patch с изменением названия категории на
# дубликат существуществующей категории
def test_patch_category_duplicate_name(client, admin, create_category):
    first = create_category("Sports")
    second = create_category("News")
    url = f"/post-categories/{second['id']}"

    response = client.patch(
        url,
        json={"category_name": first["category_name"]},
        headers=admin.headers,
    )

    assert response.status_code == 409
    assert client.get(url).json() == second


# Тест изменения названия на None
def test_patch_category_null_name(client, admin, create_category):
    category = create_category("Разработка")
    response = client.patch(
        f"/post-categories/{category['id']}",
        json={"category_name": None},
        headers=admin.headers,
    )

    assert response.status_code == 422


# Тест удаления категории с существующими постами
# (у постов должна установится категория Null)
def test_delete_category_published_posts(
    client, admin, user, create_category, create_post
):
    category = create_category("Sports")
    post = create_post(user, status="published", category_id=category["id"])
    url = f"/post-categories/{category['id']}"

    response = client.delete(url, headers=admin.headers)

    assert response.status_code == 204
    assert client.get(url).status_code == 404
    # Удаление категории обнуляет ссылку на нее у поста
    saved_post = client.get(f"/posts/{post['id']}")
    assert saved_post.status_code == 200
    assert saved_post.json()["category_id"] is None


# Тест запросов для категории поста
# доступных только админу
@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
def test_category_require_admin(client, user, create_category, method):
    category = create_category("Sports")
    url = "/post-categories"
    if method != "POST":
        url = f"{url}/{category['id']}"
    data = None if method == "DELETE" else {"category_name": "News"}

    guest = client.request(method, url, json=data)
    regular_user = client.request(method, url, json=data, headers=user.headers)

    # Не авторизованный пользователь - Unauthorized
    assert guest.status_code == 401
    # Не админ - Forbidden
    assert regular_user.status_code == 403
    assert client.get("/post-categories").json() == [category]


# Тест запроса с невалидным access токеном
def test_create_category_invalid_access_token(client):
    response = client.post(
        "/post-categories",
        json={"category_name": "News"},
        headers={"Authorization": "Bearer invalid"},
    )

    assert response.status_code == 401
