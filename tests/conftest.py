"""Programmatic image fixture generators for Milestone 0 & 1 tests."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from rule_engine.schemas import RuleProfile

PROFILES_DIR = Path(__file__).resolve().parents[1] / "packages" / "rule_engine" / "profiles"


def _to_bytes(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def amazon_profile() -> RuleProfile:
    return RuleProfile.from_json_file(PROFILES_DIR / "amazon_in_main_v1.json")


@pytest.fixture
def shopify_profile() -> RuleProfile:
    return RuleProfile.from_json_file(PROFILES_DIR / "shopify_clean_v1.json")


@pytest.fixture
def clean_white_bg_bytes() -> bytes:
    """1000x1000 sharp product-like square on pure white background."""
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    # Sharp high-contrast centered object
    draw.rectangle([300, 300, 700, 700], fill=(30, 60, 180), outline=(0, 0, 0), width=6)
    draw.ellipse([380, 380, 620, 620], fill=(220, 80, 40))
    return _to_bytes(img, "PNG")


@pytest.fixture
def cluttered_bg_bytes() -> bytes:
    """1000x1000 sharp object on a dark/cluttered border background."""
    img = Image.new("RGB", (1000, 1000), (90, 90, 90))
    draw = ImageDraw.Draw(img)
    draw.rectangle([250, 250, 750, 750], fill=(200, 50, 50), outline=(255, 255, 255), width=8)
    return _to_bytes(img, "PNG")


@pytest.fixture
def blurry_image_bytes() -> bytes:
    """1000x1000 heavily blurred image (low Laplacian variance)."""
    img = Image.new("RGB", (1000, 1000), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([350, 350, 650, 650], fill=(100, 120, 140))
    blurred = img.filter(ImageFilter.GaussianBlur(radius=18))
    return _to_bytes(blurred, "PNG")


@pytest.fixture
def low_res_bytes() -> bytes:
    """300x300 image (<450px min_short_side_px)."""
    img = Image.new("RGB", (300, 300), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([80, 80, 220, 220], fill=(20, 120, 60))
    return _to_bytes(img, "PNG")


@pytest.fixture
def cmyk_jpeg_bytes() -> bytes:
    """CMYK JPEG payload."""
    img = Image.new("CMYK", (600, 600), (0, 100, 100, 0))
    return _to_bytes(img, "JPEG")


@pytest.fixture
def exif_rotated_jpeg_bytes() -> bytes:
    """JPEG with EXIF Orientation=6 (90 deg CW -> 200x100 raw becomes 100x200) and GPS tag."""
    img = Image.new("RGB", (200, 100), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: Rotate 90 CW
    exif[0x010F] = "TestCameraMaker"  # Make
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()
