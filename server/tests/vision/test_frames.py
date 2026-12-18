"""Frame tests use synthetic images made in memory, never photos (CLAUDE.md rule 2)."""

import base64
import io
from typing import cast

import pytest
from PIL import Image

from kit_server.vision import frames
from kit_server.vision.frames import FrameUnreadableError, fit_frame
from kit_server.vision.sizing import HIGH_RES, fitted_size


def synthetic(size: tuple[int, int], fmt: str = "JPEG", mode: str = "RGB", **save: object) -> bytes:
    image = Image.new(mode, size, "orange")
    output = io.BytesIO()
    image.save(output, format=fmt, **save)  # pyright: ignore[reportArgumentType]
    return output.getvalue()


def decoded_size(jpeg: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(jpeg)) as image:
        assert image.format == "JPEG"
        return image.size


@pytest.mark.parametrize("size", [(3840, 2160), (2160, 3840), (1920, 1080)])
def test_large_frames_are_resized_to_what_claude_accepts(size: tuple[int, int]) -> None:
    fitted = fit_frame(synthetic(size))

    assert fitted.original == size
    assert fitted.sent == fitted_size(*size, HIGH_RES)
    assert decoded_size(fitted.jpeg) == fitted.sent


def test_small_frames_keep_their_size() -> None:
    fitted = fit_frame(synthetic((640, 480)))

    assert fitted.sent == fitted.original == (640, 480)
    assert decoded_size(fitted.jpeg) == (640, 480)


def test_png_with_transparency_becomes_a_jpeg() -> None:
    fitted = fit_frame(synthetic((800, 600), fmt="PNG", mode="RGBA"))

    assert decoded_size(fitted.jpeg) == (800, 600)


def test_rotation_tag_is_applied_so_sizes_are_upright() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # "rotate 90° clockwise to display"

    fitted = fit_frame(synthetic((800, 600), exif=exif))

    assert fitted.original == (600, 800)


@pytest.mark.parametrize("data", [b"", b"not an image", b"\xff\xd8\xff\xe0" + b"\x00" * 50])
def test_garbage_is_unreadable(data: bytes) -> None:
    with pytest.raises(FrameUnreadableError):
        fit_frame(data)


def test_other_formats_are_unreadable() -> None:
    with pytest.raises(FrameUnreadableError, match="not a JPEG or PNG"):
        fit_frame(synthetic((64, 64), fmt="GIF", mode="P"))


def test_implausibly_large_images_are_refused_before_decoding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(frames, "MAX_PIXELS", 1_000)

    with pytest.raises(FrameUnreadableError, match="too large"):
        fit_frame(synthetic((100, 100)))


def test_image_block_asks_the_api_to_error_rather_than_resize() -> None:
    fitted = fit_frame(synthetic((640, 480)))

    block = fitted.image_block()

    assert block.get("transformations") == {"oversized_image": "error"}
    source = cast(dict[str, str], block.get("source"))
    assert source["type"] == "base64"
    assert base64.b64decode(source["data"]) == fitted.jpeg
