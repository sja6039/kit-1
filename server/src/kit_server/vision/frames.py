"""Decode a camera frame, fit it for Claude, and build the image block to send.

Everything happens in memory; frames are never written anywhere (CLAUDE.md rule 2).
"""

import base64
import io
import warnings
from dataclasses import dataclass

from anthropic.types.beta import BetaImageBlockParam
from PIL import Image, ImageOps

from kit_server.vision.sizing import HIGH_RES, ImageLimits, fitted_size

# A 4K frame is 8.3 megapixels. Anything over this is not a webcam frame, and decoding it
# could use gigabytes of memory (a "decompression bomb").
MAX_PIXELS = 40_000_000

# Good enough that text on chips stays legible; a full-size frame comes out around 300 KB.
JPEG_QUALITY = 90


class FrameUnreadableError(ValueError):
    """The bytes aren't an image Pillow can decode, or it's implausibly large."""


@dataclass(frozen=True)
class FittedFrame:
    jpeg: bytes
    # The size sent to Claude: its boxes are in these pixels.
    sent: tuple[int, int]
    # The frame's own size, upright: boxes are scaled back to these pixels.
    original: tuple[int, int]

    def image_block(self) -> BetaImageBlockParam:
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": base64.b64encode(self.jpeg).decode("ascii"),
            },
            # We already resized; if our maths and the API's ever disagree, fail loudly
            # rather than let every box drift (CLAUDE.md rule 5).
            "transformations": {"oversized_image": "error"},
        }


def fit_frame(data: bytes, limits: ImageLimits = HIGH_RES) -> FittedFrame:
    """Decode a JPEG or PNG frame and re-encode it as a JPEG Claude won't resize."""
    try:
        with warnings.catch_warnings():
            # Pillow warns, then errors, past its own size limit; treat both as unreadable.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as opened:
                if opened.format not in ("JPEG", "PNG"):
                    raise FrameUnreadableError(f"not a JPEG or PNG ({opened.format})")
                if opened.width * opened.height > MAX_PIXELS:
                    raise FrameUnreadableError(
                        f"{opened.width}x{opened.height} is too large for a camera frame"
                    )
                # Turn a phone-style "rotate me" tag into real pixels, so boxes match what
                # the app shows.
                image = ImageOps.exif_transpose(opened).convert("RGB")
    except FrameUnreadableError:
        raise
    except (
        OSError,
        ValueError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ) as error:
        raise FrameUnreadableError(str(error)) from None

    original = image.size
    sent = fitted_size(*original, limits)
    if sent != original:
        image = image.resize(sent, Image.Resampling.LANCZOS)  # pyright: ignore[reportUnknownMemberType]  # loosely typed in Pillow
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=JPEG_QUALITY)
    return FittedFrame(jpeg=output.getvalue(), sent=sent, original=original)
