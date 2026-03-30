"""Utility functions for CleanPages."""

from __future__ import annotations

import logging
import os
import sys
import hashlib
import mimetypes
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

import yaml

LOGGER = logging.getLogger(__name__)


@dataclass
class CleanPagesConfig:
    """Configuration for CleanPages."""

    ad_domains: list[str]
    ad_patterns: list[str]
    ad_classes: list[str]
    ad_ids: list[str]
    remove_interstitial_pages: bool
    remove_sponsored_content: bool
    min_ad_image_width: int
    min_ad_image_height: int
    output_dir: Optional[str]
    overwrite: bool

    @classmethod
    def default(cls) -> "CleanPagesConfig":
        """Return default configuration."""
        return cls(
            ad_domains=[
                "doubleclick.net",
                "googlesyndication.com",
                "googleadservices.com",
                "amazon-adsystem.com",
                "adnxs.com",
                "adsrvr.org",
                "advertising.com",
                "outbrain.com",
                "taboola.com",
                "criteo.com",
            ],
            ad_patterns=[
                r"advertisement",
                r"sponsored",
                r"ad-",
                r"-ad-",
                r"promo",
                r"banner",
                r"subscribe.*now",
                r"click.*here.*buy",
            ],
            ad_classes=[
                "ad",
                "ads",
                "advertisement",
                "advertising",
                "sponsored",
                "promo",
                "promotion",
                "banner",
                "sidebar-ad",
                "footer-ad",
                "header-ad",
                "amazon-ads",
                "google-ad",
                "sponsor",
            ],
            ad_ids=[
                "ad",
                "ads",
                "advertisement",
                "sponsored",
                "google_ads",
                "amazon-ads",
                "banner-ad",
            ],
            remove_interstitial_pages=True,
            remove_sponsored_content=True,
            min_ad_image_width=300,
            min_ad_image_height=50,
            output_dir=None,
            overwrite=False,
        )

    @classmethod
    def from_file(cls, path: str | Path) -> "CleanPagesConfig":
        """Load configuration from YAML file."""
        config = cls.default()
        path = Path(path)

        if not path.exists():
            LOGGER.warning(f"Config file not found: {path}, using defaults")
            return config

        with open(path, "r") as f:
            data = yaml.safe_load(f) or {}

        for key, value in data.items():
            if hasattr(config, key):
                setattr(config, key, value)

        return config

    def to_file(self, path: str | Path) -> None:
        """Save configuration to YAML file."""
        path = Path(path)

        data = {
            "ad_domains": self.ad_domains,
            "ad_patterns": self.ad_patterns,
            "ad_classes": self.ad_classes,
            "ad_ids": self.ad_ids,
            "remove_interstitial_pages": self.remove_interstitial_pages,
            "remove_sponsored_content": self.remove_sponsored_content,
            "min_ad_image_width": self.min_ad_image_width,
            "min_ad_image_height": self.min_ad_image_height,
            "output_dir": self.output_dir,
            "overwrite": self.overwrite,
        }

        with open(path, "w") as f:
            yaml.dump(data, f, default_flow_style=False)


def setup_logging(verbose: bool = False, quiet: bool = False) -> None:
    """Configure logging for CleanPages."""
    level = logging.WARNING
    if verbose:
        level = logging.DEBUG
    elif quiet:
        level = logging.ERROR

    logging.basicConfig(
        level=level,
        format="%(levelname)s: %(message)s",
        stream=sys.stdout,
    )


def get_file_hash(path: str | Path) -> str:
    """Calculate SHA256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def get_mime_type(path: str | Path) -> Optional[str]:
    """Get MIME type of a file."""
    mime_type, _ = mimetypes.guess_type(str(path))
    return mime_type


def is_ebook(path: str | Path) -> bool:
    """Check if a file is a supported ebook format."""
    path = Path(path)
    ext = path.suffix.lower()
    supported = {".epub", ".mobi", ".azw", ".azw3", ".azw4", ".pdf"}
    return ext in supported


def ensure_output_dir(output_dir: Optional[str | Path]) -> Optional[Path]:
    """Ensure output directory exists."""
    if output_dir is None:
        return None

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    return output_path


def get_output_path(
    input_path: str | Path,
    output_dir: Optional[str | Path],
    suffix: str = "_clean",
    ext: Optional[str] = None,
    overwrite: bool = False,
) -> Path:
    """Generate output path for cleaned ebook."""
    input_path = Path(input_path)

    if ext is None:
        ext = input_path.suffix

    base_name = input_path.stem

    if output_dir:
        output_path = Path(output_dir) / f"{base_name}{suffix}{ext}"
    else:
        output_path = input_path.parent / f"{base_name}{suffix}{ext}"

    if output_path.exists() and not overwrite:
        counter = 1
        while output_path.exists():
            output_path = (
                Path(output_path.parent) / f"{base_name}{suffix}_{counter}{ext}"
            )
            counter += 1

    return output_path


def count_elements(soup, selector: str) -> int:
    """Count elements matching a CSS selector."""
    try:
        return len(soup.select(selector))
    except Exception:
        return 0


def safe_filename(name: str, max_length: int = 255) -> str:
    """Sanitize a string for use as a filename."""
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        name = name.replace(char, "_")
    name = name.strip(". ")
    if len(name) > max_length:
        name = name[:max_length]
    return name or "untitled"
