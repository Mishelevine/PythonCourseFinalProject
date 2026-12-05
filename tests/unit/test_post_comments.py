import pytest


# Фикстура создания комментария к посту
@pytest.fixture
def create_comment(client):
    def create(post, author, text="Comment 123"):
        response = client.post(
            f"/posts/{post['id']}/comments",
            json={"content_text": text},
            headers=author.headers,
        )
        assert response.status_code == 201, response.text
        return response.json()

    return create


# Тест создания комментария
def test_create_comment(client, user, other_user, create_post):
    post = create_post(user, status="published")
    text = "Comment 123"
    response = client.post(
        f"/posts/{post['id']}/comments",
        json={"content_text": text},
        headers=other_user.headers,
    )

    assert response.status_code == 201
    comment = response.json()
    # проверяеам привязнный пост
    assert comment["post_id"] == post["id"]
    # Проверяем привязанного пользователя
    assert comment["user_id"] == other_user.id
    # Проверяем тект комментария
    assert comment["content_text"] == text


# Тест создания комментария с пустым или слишком длинным текстом
@pytest.mark.parametrize("text", ["", "  ", "а" * 5001])
def test_create_comment_invalid_text(client, user, create_post, text):
    post = create_post(user, status="published")
    url = f"/posts/{post['id']}/comments"

    response = client.post(
        url, json={"content_text": text}, headers=user.headers
    )

    assert response.status_code == 422
    assert client.get(url).json() == []


# Проверка чтения и создания комментариев к черновику
def test_comments_on_draft(client, user, create_post):
    draft = create_post(user)
    url = f"/posts/{draft['id']}/comments"

    # Автору доступен список комментариев к черновику
    assert client.get(url, headers=user.headers).json() == []
    # Добавлять комментарии можно только после публикации
    response = client.post(
        url, json={"content_text": "Comment 123"}, headers=user.headers
    )
    assert response.status_code == 403
    assert client.get(url).status_code == 404


# Проверка получния комментариев к посту и смещения
def test_list_post_comments_with_offset(
    client, user, create_post, create_comment
):
    post = create_post(user, status="published")
    first = create_comment(post, user, "Comment 1")
    second = create_comment(post, user, "Comment 2")
    url = f"/posts/{post['id']}/comments"

    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == [first, second]
    page = client.get(url, params={"offset": 1, "limit": 1})
    assert page.status_code == 200
    assert page.json() == [second]
    assert client.get(url, params={"limit": 101}).status_code == 422


# Проверка получения комментария для поста
# в статусе черновика и нет
def test_get_comment_by_post_status(client, user, create_post, create_comment):
    post = create_post(user, status="published")
    comment = create_comment(post, user)
    url = f"/comments/{comment['id']}"

    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == comment

    # Если пост вернулся в черновик, его комментарии тоже скрываются
    updated = client.patch(
        f"/posts/{post['id']}", json={"status": "draft"}, headers=user.headers
    )
    assert updated.status_code == 200
    assert client.get(url).status_code == 404
    assert client.get(url, headers=user.headers).json() == comment


# Тест изменения комментария
def test_patch_comment(
    client, user, other_user, admin, create_post, create_comment
):
    post = create_post(user, status="published")
    comment = create_comment(post, other_user)
    url = f"/comments/{comment['id']}"
    data = {"content_text": "Исправленный текст"}

    # ни другой пользователь ни администратор,
    # не может изменить комментарий
    for editor in (user, admin):
        response = client.patch(url, json=data, headers=editor.headers)
        assert response.status_code == 403

    response = client.patch(url, json=data, headers=other_user.headers)

    assert response.status_code == 200
    assert response.json()["content_text"] == data["content_text"]
    assert response.json()["user_id"] == other_user.id
    assert client.get(url).json() == response.json()


# Параметризованный тест удаления комментария автором или админом
@pytest.mark.parametrize("delete_as_admin", [False, True])
def test_delete_comment_by_author_or_admin(
    client,
    user,
    other_user,
    admin,
    create_post,
    create_comment,
    delete_as_admin,
):
    post = create_post(user, status="published")
    comment = create_comment(post, other_user)
    url = f"/comments/{comment['id']}"

    # попытка удаления другим пользователем
    assert client.delete(url, headers=user.headers).status_code == 403

    deleter = admin if delete_as_admin else other_user
    response = client.delete(url, headers=deleter.headers)

    assert response.status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(f"/posts/{post['id']}/comments").json() == []
