from io import BytesIO

import pytest
from PIL import Image


# Фикстура тестового PNG для загрузки
@pytest.fixture
def png_image():
    buffer = BytesIO()
    with Image.new("RGB", (32, 16), "red") as image:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


# Фикстура отправки запроса на загрузку изображения к посту
@pytest.fixture
def upload_image(client, png_image):
    def upload(post, author, data=png_image):
        return client.post(
            f"/posts/{post['id']}/images",
            files={"file": ("image.png", data, "image/png")},
            headers=author.headers,
        )

    return upload


# Проверка загрузки PNG и получения уменьшенного WebP
def test_upload_and_get_webp_image(
    client, user, create_post, upload_image, monkeypatch
):
    from app.core.config import settings

    # Устанавливаем максимальную ширину меньше тестового изображения
    monkeypatch.setattr(settings, "image_max_width", 16)
    post = create_post(user, status="published")

    uploaded = upload_image(post, user)
    assert uploaded.status_code == 201
    image = uploaded.json()

    assert image["content_type"] == "image/webp"
    assert image["position"] == 0
    assert image["url"] == f"/posts/{post['id']}/images/{image['id']}"

    # Получем изображение по url
    downloaded = client.get(image["url"])

    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"] == "image/webp"
    assert len(downloaded.content) == image["size_bytes"]

    # Проверяем формат и размеры сохраненного файла
    with Image.open(BytesIO(downloaded.content)) as saved:
        assert saved.format == "WEBP"
        assert saved.size == (16, 8)


# Проверка порядка изображений в черновике и доступа к ним
def test_list_draft_images(client, user, create_post, upload_image):
    draft = create_post(user)
    url = f"/posts/{draft['id']}/images"

    # Загружаем два изобрадения
    first = upload_image(draft, user)
    second = upload_image(draft, user)
    assert first.status_code == second.status_code == 201

    response = client.get(url, headers=user.headers)

    assert response.status_code == 200
    assert response.json() == [first.json(), second.json()]
    assert [image["position"] for image in response.json()] == [0, 1]
    assert client.get(url).status_code == 404
    assert client.get(first.json()["url"]).status_code == 404


# Тест загрузки файла, который нельзя прочитать как изображение
def test_upload_invalid_image(client, user, create_post, upload_image):
    post = create_post(user, status="published")

    response = upload_image(post, user, b"not an image")

    assert response.status_code == 422
    assert client.get(f"/posts/{post['id']}/images").json() == []


# Тест загрузки изображения на границе лимита размера файла
def test_upload_image_size_limit(
    client, user, create_post, upload_image, png_image, monkeypatch
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "max_image_size_bytes", len(png_image))
    post = create_post(user, status="published")

    # Загружаем файл ровно в лимит, затем превышаем его на один байт
    assert upload_image(post, user, png_image).status_code == 201
    response = upload_image(post, user, png_image + b"x")

    assert response.status_code == 413
    assert len(client.get(f"/posts/{post['id']}/images").json()) == 1


# Тест загрузки изображения с числом пикселей выше лимита
def test_upload_image_pixel_limit(
    user, create_post, upload_image, monkeypatch
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "max_image_pixels", 32 * 16 - 1)
    post = create_post(user, status="published")

    response = upload_image(post, user)

    assert response.status_code == 422
    assert response.json()["detail"] == "Image resolution is too large"


# Тест загрузки анимированного PNG
def test_upload_animated_image(user, create_post, upload_image):
    buffer = BytesIO()
    with (
        Image.new("RGB", (8, 8), "red") as first,
        Image.new("RGB", (8, 8), "blue") as second,
    ):
        first.save(buffer, format="PNG", save_all=True, append_images=[second])
    post = create_post(user, status="published")

    response = upload_image(post, user, buffer.getvalue())

    assert response.status_code == 422
    assert response.json()["detail"] == "Animated images are not allowed"


# Проверка лимита количества изображений на один пост
def test_upload_images_per_post_limit(
    client, user, create_post, upload_image, images_dir, monkeypatch
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "max_images_per_post", 2)
    post = create_post(user, status="published")
    another_post = create_post(user, status="published")

    assert upload_image(post, user).status_code == 201
    assert upload_image(post, user).status_code == 201
    assert upload_image(post, user).status_code == 409
    # Лимит считается отдельно для каждого поста
    assert upload_image(another_post, user).status_code == 201
    assert len(client.get(f"/posts/{post['id']}/images").json()) == 2
    assert len(list(images_dir.glob("*.webp"))) == 3


# Тест запроса изображения после удаления его файла с диска
def test_get_missing_image_file(
    client, user, create_post, upload_image, images_dir
):
    post = create_post(user, status="published")
    uploaded = upload_image(post, user)
    assert uploaded.status_code == 201

    # Проверяем запрос, когда запись в БД есть, а файла на диске нет
    (image_file,) = images_dir.iterdir()
    image_file.unlink()
    response = client.get(uploaded.json()["url"])

    assert response.status_code == 404
    assert response.json()["detail"] == "Image file not found"


# Тест получения и удаления изображения по id другого поста
def test_get_and_delete_image_wrong_post(
    client, user, create_post, upload_image
):
    post = create_post(user, status="published")
    another_post = create_post(user, status="published")
    uploaded = upload_image(post, user)
    assert uploaded.status_code == 201
    image_id = uploaded.json()["id"]
    wrong_url = f"/posts/{another_post['id']}/images/{image_id}"

    assert client.get(wrong_url).status_code == 404
    assert client.delete(wrong_url, headers=user.headers).status_code == 404
    assert client.get(uploaded.json()["url"]).status_code == 200


# Проверка прав администратора
# на загрузку и удаление изображения
def test_delete_image_by_admin(
    client, user, other_user, admin, create_post, upload_image, images_dir
):
    post = create_post(user, status="published")
    assert upload_image(post, other_user).status_code == 403
    uploaded = upload_image(post, user)
    assert uploaded.status_code == 201
    url = uploaded.json()["url"]

    # Пользователь не может удалить чужое фото
    assert client.delete(url, headers=other_user.headers).status_code == 403

    response = client.delete(url, headers=admin.headers)

    assert response.status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(f"/posts/{post['id']}/images").json() == []


# Проверка удаления файлов изображений вместе с постом
def test_delete_post_with_images(
    client, user, create_post, upload_image, images_dir
):
    post = create_post(user)
    uploaded = upload_image(post, user)
    assert uploaded.status_code == 201
    assert list(images_dir.iterdir())

    response = client.delete(f"/posts/{post['id']}", headers=user.headers)

    assert response.status_code == 204
    assert list(images_dir.iterdir()) == []
