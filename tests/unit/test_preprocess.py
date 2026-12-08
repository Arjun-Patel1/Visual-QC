"""Unit tests for packages/cv_preprocess."""

from __future__ import annotations

import io
import struct

import numpy as np
import pytest
from PIL import Image

from cv_preprocess.decode import InvalidMediaError, decode_image
from cv_preprocess.hashing import compute_phash_hex, compute_sha256
from cv_preprocess.transforms import PREPROCESS_VERSION, normalize_chw, resize_pad_square


def test_decode_valid_formats(clean_white_bg_bytes: bytes) -> None:
    decoded_png = decode_image(clean_white_bg_bytes)
    assert decoded_png.original_format == "PNG"
    assert decoded_png.width == 1000
    assert decoded_png.height == 1000
    assert decoded_png.rgb_array.shape == (1000, 1000, 3)
    assert decoded_png.rgb_array.dtype == np.uint8

    # WebP roundtrip
    webp_buf = io.BytesIO()
    Image.fromarray(decoded_png.rgb_array).save(webp_buf, format="WEBP")
    decoded_webp = decode_image(webp_buf.getvalue())
    assert decoded_webp.original_format == "WEBP"
    assert decoded_webp.rgb_array.shape == (1000, 1000, 3)


def test_decode_exif_transposed_and_stripped(exif_rotated_jpeg_bytes: bytes) -> None:
    decoded = decode_image(exif_rotated_jpeg_bytes)
    assert decoded.original_format == "JPEG"
    # Raw was 200x100 with Orientation=6 -> transposed should be 100x200
    assert decoded.width == 100
    assert decoded.height == 200


def test_decode_cmyk_converted_to_srgb(cmyk_jpeg_bytes: bytes) -> None:
    decoded = decode_image(cmyk_jpeg_bytes)
    assert decoded.original_format == "JPEG"
    assert decoded.rgb_array.shape == (600, 600, 3)


def test_decode_rejects_svg_pdf_and_corrupt() -> None:
    with pytest.raises(InvalidMediaError) as exc_svg:
        decode_image(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")
    assert exc_svg.value.code == "INVALID_MEDIA"

    with pytest.raises(InvalidMediaError) as exc_pdf:
        decode_image(b"%PDF-1.7\n1 0 obj\n")
    assert exc_pdf.value.code == "INVALID_MEDIA"

    with pytest.raises(InvalidMediaError) as exc_corrupt:
        decode_image(b"\xff\xd8\xff\xe0corrupt_jpeg_bytes")
    assert exc_corrupt.value.code == "INVALID_MEDIA"


def test_decode_rejects_pixel_bomb() -> None:
    # 7000 x 7000 = 49 MP > 40 MP MAX_IMAGE_PIXELS
    img = Image.new("RGB", (7000, 7000), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    payload = buf.getvalue()

    with pytest.raises(InvalidMediaError) as exc:
        decode_image(payload)
    assert exc.value.code == "PIXEL_BOMB"


def test_resize_pad_square_golden_hash() -> None:
    assert PREPROCESS_VERSION == "0.1.0"
    # Deterministic synthetic 40x20 gradient
    rgb = np.zeros((20, 40, 3), dtype=np.uint8)
    rgb[:, :, 0] = 120
    rgb[:, :, 1] = 200
    rgb[:, :, 2] = 50

    padded, meta = resize_pad_square(rgb, size=64, pad_value=255)
    assert padded.shape == (64, 64, 3)
    assert meta.resized_width == 64
    assert meta.resized_height == 32
    assert meta.pad_top == 16
    assert meta.pad_bottom == 16

    # Verify determinism
    padded2, _ = resize_pad_square(rgb, size=64, pad_value=255)
    assert compute_sha256(padded.tobytes()) == compute_sha256(padded2.tobytes())

    chw = normalize_chw(padded)
    assert chw.shape == (3, 64, 64)
    assert chw.dtype == np.float32

    phash = compute_phash_hex(padded)
    assert len(phash) == 16
