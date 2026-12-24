import pytest
from PIL import Image

from ml_integration_hub.integrations.image_storage import ImageStorage, ImageValidationError


def make_image(format_name: str = "PNG", size: tuple[int, int] = (32, 24)) -> bytes:
    import io

    stream = io.BytesIO()
    Image.new("RGB", size, (30, 120, 220)).save(stream, format=format_name)
    return stream.getvalue()


def test_inspect_validates_png_metadata() -> None:
    content = make_image()
    image_format, media_type, width, height = ImageStorage.inspect(content, 100_000)

    assert (image_format, media_type, width, height) == ("PNG", "image/png", 32, 24)


def test_inspect_rejects_non_image_payload() -> None:
    with pytest.raises(ImageValidationError, match="корректным изображением"):
        ImageStorage.inspect(b"not an image", 100_000)


def test_inspect_rejects_unsupported_format() -> None:
    content = make_image("GIF")
    with pytest.raises(ImageValidationError, match="JPEG, PNG и WebP"):
        ImageStorage.inspect(content, 100_000)


def test_inspect_rejects_too_many_pixels() -> None:
    content = make_image(size=(100, 100))
    with pytest.raises(ImageValidationError, match="превышает лимит"):
        ImageStorage.inspect(content, 9_999)


@pytest.mark.asyncio
async def test_storage_saves_and_deletes_only_generated_keys(tmp_path) -> None:
    storage = ImageStorage(tmp_path / "uploads")
    key = await storage.save(make_image(), "PNG")

    assert storage.resolve(key).is_file()
    with pytest.raises(ImageValidationError):
        storage.resolve("../secrets.env")

    await storage.delete(key)
    assert not storage.resolve(key).exists()
