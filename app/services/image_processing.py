import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings


class InvalidImageError(ValueError):
    pass


class ImageTooLargeError(ValueError):
    pass


# С помощью библиотеки Pillow проверяем поступивший в запросе файл
def prepare_post_image(data: bytes) -> bytes:
    # Отклоняем файл, если его размер превышает допустимый
    if len(data) > settings.max_image_size_bytes:
        raise ImageTooLargeError("Image file is too large")

    try:
        # Предупреждение Pillow о бомбе сразу обрабатываем как ошибку
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(
                # Разрешаем только данные типы изображений
                BytesIO(data),
                formats=["JPEG", "PNG", "WEBP"],
            ) as source:
                # Ограничиваем число пикселей
                # до распаковки файла в память
                if source.width * source.height > settings.max_image_pixels:
                    raise InvalidImageError("Image resolution is too large")
                # Принимаем только статичные изображения, без анимации
                if getattr(source, "is_animated", False):
                    raise InvalidImageError("Animated images are not allowed")

                source.load()
                with ImageOps.exif_transpose(source) as oriented:
                    oriented.thumbnail(
                        (settings.image_max_width, settings.image_max_height),
                        Image.Resampling.LANCZOS,
                    )
                    with oriented.convert("RGBA") as image:
                        # Сохраняем только пиксели,
                        # без EXIF, XMP и профиля
                        image.info.clear()
                        result = BytesIO()
                        image.save(
                            result,
                            format="WEBP",
                            quality=85,
                            exif=b"",
                            xmp=b"",
                            icc_profile=b"",
                        )
                        return result.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ) as error:
        # Отклоняем поврежденные файлы,
        # неподдерживаемые форматы и фото-бомбы
        raise InvalidImageError("Invalid or unsupported image") from error
