"""Deterministic, hardened image decoder with magic-byte and pixel-bomb guards."""

from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_PIXELS = 40_000_000


class InvalidMediaError(ValueError):
    """Raised when input bytes are unsupported, corrupt, animated, or exceed pixel limits."""

    def __init__(self, message: str, code: str = "INVALID_MEDIA") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DecodedImage:
    """Decoded sRGB image with EXIF/PII stripped."""

    rgb_array: np.ndarray
    width: int
    height: int
    original_format: str


def _detect_magic_format(raw_bytes: bytes) -> str:
    """Validate magic bytes before passing to PIL. Only JPEG, PNG, and WebP are allowed."""
    if len(raw_bytes) < 12:
        raise InvalidMediaError("Payload too short to be a valid image", code="INVALID_MEDIA")

    # JPEG: FF D8 FF
    if raw_bytes[:3] == b"\xff\xd8\xff":
        return "JPEG"

    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if raw_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"

    # WebP: RIFF....WEBP
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return "WEBP"

    raise InvalidMediaError(
        "Unsupported or disallowed media format; only JPEG, PNG, and WebP are permitted",
        code="INVALID_MEDIA",
    )


def decode_image(raw_bytes: bytes) -> DecodedImage:
    """Decode raw image bytes into an sRGB numpy array with EXIF/PII stripped."""
    expected_format = _detect_magic_format(raw_bytes)

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.format != expected_format:
                raise InvalidMediaError(
                    f"Header format {img.format!r} does not match magic bytes {expected_format!r}",
                    code="INVALID_MEDIA",
                )

            # Check header dimensions before full pixel decode or frame inspection
            width, height = img.size
            if width <= 0 or height <= 0:
                raise InvalidMediaError("Image has non-positive dimensions", code="INVALID_MEDIA")
            if width * height > MAX_IMAGE_PIXELS:
                raise InvalidMediaError(
                    f"Image dimensions {width}x{height} exceed MAX_IMAGE_PIXELS ({MAX_IMAGE_PIXELS})",
                    code="PIXEL_BOMB",
                )

            # Reject animated WebP or multi-frame images
            if getattr(img, "is_animated", False) or getattr(img, "n_frames", 1) > 1:
                raise InvalidMediaError("Animated images are not supported", code="INVALID_MEDIA")

            # Apply EXIF orientation transpose before stripping metadata
            transposed = ImageOps.exif_transpose(img)

            # Convert CMYK / LA / P / RGBA / L safely to RGB (sRGB)
            if transposed.mode == "RGBA":
                background = Image.new("RGB", transposed.size, (255, 255, 255))
                background.paste(transposed, mask=transposed.split()[3])
                rgb_img = background
            elif transposed.mode == "LA":
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[3])
                rgb_img = background
            elif transposed.mode != "RGB":
                rgb_img = transposed.convert("RGB")
            else:
                rgb_img = transposed

            # Converting to numpy array strips all EXIF/GPS/camera metadata
            rgb_array = np.asarray(rgb_img, dtype=np.uint8).copy()
            out_h, out_w = rgb_array.shape[:2]

            return DecodedImage(
                rgb_array=rgb_array,
                width=out_w,
                height=out_h,
                original_format=expected_format,
            )
    except InvalidMediaError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidMediaError(f"Failed to decode image: {exc}", code="INVALID_MEDIA") from exc
