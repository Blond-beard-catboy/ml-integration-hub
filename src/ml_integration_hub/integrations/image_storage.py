import asyncio
import hashlib
import io
import os
import re
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError


class ImageValidationError(ValueError):
    """Raised when an uploaded file is not a supported safe image."""


@dataclass(frozen=True)
class ImageMetadata:
    storage_key: str
    sha256: str
    format: str
    media_type: str
    width: int
    height: int
    size_bytes: int


FORMAT_DETAILS = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
    "WEBP": (".webp", "image/webp"),
}
STORAGE_KEY_PATTERN = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")


class ImageStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    @staticmethod
    def inspect(content: bytes, max_pixels: int) -> tuple[str, str, int, int]:
        if not content:
            raise ImageValidationError("Изображение пустое")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(content)) as image:
                    image_format = (image.format or "").upper()
                    width, height = image.size
                    if image_format not in FORMAT_DETAILS:
                        raise ImageValidationError("Поддерживаются только JPEG, PNG и WebP")
                    if width < 1 or height < 1 or width * height > max_pixels:
                        raise ImageValidationError(
                            f"Размер изображения превышает лимит {max_pixels:,} пикселей"
                        )
                    image.verify()
        except ImageValidationError:
            raise
        except (
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ) as exc:
            raise ImageValidationError("Файл не является корректным изображением") from exc
        extension, media_type = FORMAT_DETAILS[image_format]
        return image_format, media_type, width, height

    async def save(self, content: bytes, image_format: str) -> str:
        extension, _ = FORMAT_DETAILS[image_format]
        storage_key = f"{uuid.uuid4().hex}{extension}"
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / storage_key
        temporary = self.root / f".{storage_key}.tmp"

        def write_atomically() -> None:
            temporary.write_bytes(content)
            os.replace(temporary, target)

        await asyncio.to_thread(write_atomically)
        return storage_key

    async def delete(self, storage_key: str) -> None:
        path = self.resolve(storage_key)
        await asyncio.to_thread(path.unlink, missing_ok=True)

    def resolve(self, storage_key: str) -> Path:
        if not STORAGE_KEY_PATTERN.fullmatch(storage_key):
            raise ImageValidationError("Некорректный ключ изображения")
        return self.root / storage_key

    @staticmethod
    def sha256(content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()
