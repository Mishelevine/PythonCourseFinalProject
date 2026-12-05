from collections.abc import Callable
from io import BytesIO

import httpx
from PIL import Image


# Регистрация пользователя и получение его токена
def register_and_login(
    client: httpx.Client, login: str, password: str
) -> tuple[int, dict[str, str]]:
    credentials = {"login": login, "password": password}
    registered = client.post("/auth/register", json=credentials)
    assert registered.status_code == 201, registered.text

    logged_in = client.post("/auth/login", json=credentials)
    assert logged_in.status_code == 200, logged_in.text
    token = logged_in.json()["access_token"]
    return registered.json()["id"], {"Authorization": f"Bearer {token}"}


# Публикация поста и проверка его чтения
def test_publish_post_and_reader_check(
    e2e_client: httpx.Client,
    password: str,
    make_png: Callable[[int, int], bytes],
) -> None:
    client = e2e_client
    author_id, author_headers = register_and_login(client, "author", password)
    reader_id, reader_headers = register_and_login(client, "reader", password)

    # Создание черновика
    created = client.post(
        "/posts",
        json={"title": "New post", "content_text": "Text"},
        headers=author_headers,
    )
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["status"] == "draft"
    assert draft["user_id"] == author_id

    # Загрузка изображения
    post_url = f"/posts/{draft['id']}"
    images_url = f"{post_url}/images"
    uploaded = client.post(
        images_url,
        files={"file": ("image.png", make_png(32, 32), "image/png")},
        headers=author_headers,
    )
    assert uploaded.status_code == 201, uploaded.text
    uploaded_image = uploaded.json()

    # Читатель получает доступ к посту только после публикации
    hidden = client.get(post_url, headers=reader_headers)
    assert hidden.status_code == 404, hidden.text

    published = client.patch(
        post_url, json={"status": "published"}, headers=author_headers
    )
    assert published.status_code == 200, published.text

    visible = client.get(post_url, headers=reader_headers)
    assert visible.status_code == 200, visible.text
    post = visible.json()
    assert post["id"] == draft["id"]
    assert post["status"] == "published"
    likes_before = post["likes_count"]

    # Загрузка фото, прикрепленного к посту,
    # и его проверка
    listed = client.get(images_url, headers=reader_headers)
    assert listed.status_code == 200, listed.text
    assert uploaded_image in listed.json()

    downloaded = client.get(uploaded_image["url"], headers=reader_headers)
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"] == "image/webp"
    with Image.open(BytesIO(downloaded.content)) as image:
        assert image.format == "WEBP"
        image.load()
        assert image.size == (32, 32)

    # Добавление комментария и лайка от читателя
    comments_url = f"{post_url}/comments"
    comment_text = "Comment1234"
    commented = client.post(
        comments_url,
        json={"content_text": comment_text},
        headers=reader_headers,
    )
    assert commented.status_code == 201, commented.text
    comment = commented.json()

    liked = client.put(f"{post_url}/likes/me", headers=reader_headers)
    assert liked.status_code == 201, liked.text

    # Проверка комментария и счетчика лайков
    comments = client.get(comments_url, headers=reader_headers)
    assert comments.status_code == 200, comments.text
    assert comment in comments.json()
    assert comment["post_id"] == draft["id"]
    assert comment["user_id"] == reader_id
    assert comment["content_text"] == comment_text

    updated = client.get(post_url, headers=reader_headers)
    assert updated.status_code == 200, updated.text
    assert updated.json()["likes_count"] == likes_before + 1
