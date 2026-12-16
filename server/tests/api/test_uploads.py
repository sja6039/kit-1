import pytest

from kit_server.api.uploads import (
    MAX_AUDIO_BYTES,
    AudioFormatError,
    AudioTooLongError,
    AudioUnreadableError,
    ImageKind,
    check_wav,
    image_kind,
)
from tests.fakes import TINY_JPEG, TINY_PNG, make_wav


def test_accepts_16k_mono_16bit_wav() -> None:
    check_wav(make_wav(2.0))


def test_a_full_60_seconds_fits_the_byte_limit() -> None:
    wav = make_wav(60.0)

    check_wav(wav)
    assert len(wav) <= MAX_AUDIO_BYTES


@pytest.mark.parametrize("data", [b"", b"not audio", b"RIFF\x00\x00"])
def test_garbage_is_unreadable(data: bytes) -> None:
    with pytest.raises(AudioUnreadableError):
        check_wav(data)


@pytest.mark.parametrize(
    ("kwargs", "detail"),
    [
        ({"rate": 44_100}, "44100 Hz"),
        ({"channels": 2}, "2 channel"),
        ({"sample_width": 1}, "8-bit"),
    ],
)
def test_wrong_format_says_what_it_got(kwargs: dict[str, int], detail: str) -> None:
    with pytest.raises(AudioFormatError, match=detail):
        check_wav(make_wav(0.5, **kwargs))


def test_over_60_seconds_is_too_long() -> None:
    with pytest.raises(AudioTooLongError):
        check_wav(make_wav(60.5))


@pytest.mark.parametrize(
    ("data", "kind"),
    [(TINY_JPEG, ImageKind.JPEG), (TINY_PNG, ImageKind.PNG), (b"GIF89a", None), (b"", None)],
)
def test_image_kind_by_signature(data: bytes, kind: ImageKind | None) -> None:
    assert image_kind(data) == kind
