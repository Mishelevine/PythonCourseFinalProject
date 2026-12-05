# Тест повторного лайка и проверки общего счетчика
def test_put_duplicate_like(client, user, other_user, create_post):
    post = create_post(user, status="published")
    post_url = f"/posts/{post['id']}"
    url = f"{post_url}/likes/me"

    # Неавтаризованный пользователь - Unauthorized
    assert client.put(url).status_code == 401
    # установка лайка - Created
    assert client.put(url, headers=other_user.headers).status_code == 201
    # Повторная установка лайка - No Content
    assert client.put(url, headers=other_user.headers).status_code == 204

    # Счетчик общий, is_liked зависит от пользователя
    public = client.get(post_url).json()
    assert public["likes_count"] == 1
    assert public["is_liked"] is False
    liked = client.get("/posts", headers=other_user.headers).json()[0]
    assert liked["likes_count"] == 1
    assert liked["is_liked"] is True


# Тест лайка черновика автором и другим пользователем
def test_put_like_on_draft(client, user, other_user, create_post):
    draft = create_post(user)
    url = f"/posts/{draft['id']}/likes/me"

    assert client.put(url, headers=user.headers).status_code == 403
    assert client.put(url, headers=other_user.headers).status_code == 404


# Тест удаления своего лайка у поста с двумя лайками
def test_delete_own_like(client, user, other_user, create_post):
    post = create_post(user, status="published")
    post_url = f"/posts/{post['id']}"
    url = f"{post_url}/likes/me"
    for reader in (user, other_user):
        assert client.put(url, headers=reader.headers).status_code == 201

    response = client.delete(url, headers=other_user.headers)

    assert response.status_code == 204
    assert client.delete(url, headers=other_user.headers).status_code == 204
    for reader, liked in ((user, True), (other_user, False)):
        data = client.get(post_url, headers=reader.headers).json()
        assert data["likes_count"] == 1
        assert data["is_liked"] is liked
