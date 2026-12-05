import pytest


# Проверка получения списка опубликованных постов
# с фильтрами и смещением
def test_list_published_posts_with_filters(
    client, user, other_user, create_post, create_category
):
    category = create_category("Sports")
    category_id = category["id"]
    first = create_post(user, status="published", category_id=category_id)
    second = create_post(user, status="published")
    third = create_post(
        other_user, status="published", category_id=category_id
    )
    create_post(user, category_id=category_id)

    response = client.get("/posts")
    assert response.status_code == 200
    assert [post["id"] for post in response.json()] == [
        third["id"],
        second["id"],
        first["id"],
    ]
    # При получении списка постов
    # их содержимое не должно попадать в выдачу
    assert "content_text" not in response.json()[0]

    # Получение постов конкретного автора в выбранной категории
    filtered = client.get(
        "/posts", params={"user_id": user.id, "category_id": category_id}
    )
    assert filtered.status_code == 200
    assert [post["id"] for post in filtered.json()] == [first["id"]]

    page = client.get("/posts", params={"offset": 1, "limit": 1})
    assert page.status_code == 200
    assert [post["id"] for post in page.json()] == [second["id"]]


# Параметризованный тест выдачи постов с граничными
# и невалидными параметрами запроса
@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({"limit": 1}, 200),
        ({"limit": 100}, 200),
        ({"limit": 0}, 422),
        ({"limit": 101}, 422),
        ({"offset": -1}, 422),
        ({"user_id": 0}, 422),
        ({"category_id": 0}, 422),
    ],
)
def test_list_posts_query_params(client, params, status):
    response = client.get("/posts", params=params)

    assert response.status_code == status


# Проверка выдачи своих постов и фильтра по статусу
def test_list_my_posts_with_status(client, user, other_user, create_post):
    draft = create_post(user)
    published = create_post(user, status="published")
    create_post(other_user, status="published")

    response = client.get("/posts/me", headers=user.headers)
    assert response.status_code == 200
    # При получении своих постов
    # должны отобрадатся и чрновики и опубликованные
    assert [post["id"] for post in response.json()] == [
        published["id"],
        draft["id"],
    ]

    filtered = client.get(
        "/posts/me", headers=user.headers, params={"status": "draft"}
    )
    assert filtered.status_code == 200
    assert [post["id"] for post in filtered.json()] == [draft["id"]]
    assert client.get("/posts/me").status_code == 401


# Проверка доступа к черновику для автора, админа и других пользователей
def test_get_draft_access(client, user, other_user, admin, create_post):
    draft = create_post(user)
    url = f"/posts/{draft['id']}"

    assert client.get(url).status_code == 404
    assert client.get(url, headers=other_user.headers).status_code == 404

    # Сам пользователь и админ получают доступ к чернвику
    for reader in (user, admin):
        response = client.get(url, headers=reader.headers)
        assert response.status_code == 200
        assert response.json() == draft


# Тест создания поста без статуса
# По умолчанию пост сохраняется как черновик
def test_create_post_default_status(client, user):
    response = client.post(
        "/posts",
        json={"title": "Post", "content_text": "Text"},
        headers=user.headers,
    )

    assert response.status_code == 201
    post = response.json()
    assert post["title"] == "Post"
    assert post["content_text"] == "Text"
    assert post["user_id"] == user.id
    assert post["status"] == "draft"
    assert post["published_at"] is None
    assert post["images"] == []


# Параметризованный тест создания поста с граничными
# и невалидными значениями полей
@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"title": ""}, 422),
        ({"title": "а" * 100}, 201),
        ({"title": "а" * 101}, 422),
        ({"content_text": ""}, 422),
        ({"status": "unknown"}, 422),
        ({"user_id": 42}, 422),
        ({"category_id": 0}, 422),
        ({"category_id": 999}, 404),
    ],
)
def test_create_post_fields(client, user, fields, status):
    data = {"title": "Post", "content_text": "Text", **fields}

    response = client.post("/posts", json=data, headers=user.headers)

    assert response.status_code == status


# Тест запроса PATCH для публикации и возврата поста в черновик
def test_patch_post_status(client, user, create_post):
    draft = create_post(user)
    url = f"/posts/{draft['id']}"

    response = client.patch(
        url, json={"status": "published"}, headers=user.headers
    )
    assert response.status_code == 200
    published = response.json()
    assert published["status"] == "published"
    assert published["published_at"] is not None
    assert client.get(url).json() == published

    # Возвращаем пост в черновик и проверяем публичную выдачу
    response = client.patch(
        url,
        json={"status": "draft", "title": "Post title"},
        headers=user.headers,
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Post title"
    assert response.json()["content_text"] == draft["content_text"]

    # Для остальных пользователей пост выдает - Not Found
    assert client.get(url).status_code == 404
    assert client.get("/posts").json() == []

    # При повторной публикации дата первой публикации сохраняется
    republished = client.patch(
        url, json={"status": "published"}, headers=user.headers
    )
    assert republished.status_code == 200
    assert republished.json()["published_at"] == published["published_at"]


# Тест изменения обязательных полей на None
# и привязки к несуществующей категории
@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({"title": None}, 422),
        ({"content_text": None}, 422),
        ({"status": None}, 422),
        ({"category_id": 999}, 404),
    ],
)
def test_patch_post_invalid_fields(client, user, create_post, fields, status):
    post = create_post(user)

    response = client.patch(
        f"/posts/{post['id']}", json=fields, headers=user.headers
    )

    assert response.status_code == status


# Проверка прав на изменение и удаление чужого поста
def test_patch_and_delete_post_access(
    client, user, other_user, admin, create_post
):
    post = create_post(user, status="published")
    url = f"/posts/{post['id']}"

    # Изменять пост может только автор
    for editor in (other_user, admin):
        response = client.patch(
            url, json={"title": "Text 123123"}, headers=editor.headers
        )
        assert response.status_code == 403
    assert client.delete(url, headers=other_user.headers).status_code == 403

    deleted = client.delete(url, headers=admin.headers)
    assert deleted.status_code == 204
    assert client.get(url).status_code == 404
