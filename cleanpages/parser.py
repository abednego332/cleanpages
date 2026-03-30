"""Parser module for extracting content from ebook files."""

from __future__ import annotations

import os
import zipfile
import tempfile
import shutil
from pathlib import Path
from typing import Optional, BinaryIO, Any
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
import re

from bs4 import BeautifulSoup
from lxml import etree
import logging

LOGGER = logging.getLogger(__name__)

try:
    import mobi

    MOBIPARSE_AVAILABLE = True
except ImportError:
    MOBIPARSE_AVAILABLE = False
    LOGGER.debug("mobi library not available, MOBI support limited")


@dataclass
class ParsedChapter:
    """Represents a parsed chapter from an ebook."""

    id: str
    title: str
    content: BeautifulSoup
    order: int
    is_ad: bool = False
    source_file: Optional[str] = None


@dataclass
class ParsedEbook:
    """Represents a parsed ebook with all its content."""

    title: str
    author: str
    format: str
    chapters: list[ParsedChapter] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    images: dict[str, bytes] = field(default_factory=dict)
    styles: dict[str, bytes] = field(default_factory=dict)
    other_files: dict[str, bytes] = field(default_factory=dict)
    raw_content: Optional[bytes] = None
    temp_dir: Optional[Path] = None

    def get_all_html(self) -> list[str]:
        """Get all HTML content as strings."""
        return [chapter.content.prettify() for chapter in self.chapters]

    def get_text_content(self) -> str:
        """Extract plain text from all chapters."""
        texts = []
        for chapter in self.chapters:
            if not chapter.is_ad:
                texts.append(chapter.content.get_text(separator="\n", strip=True))
        return "\n\n".join(texts)

    def cleanup(self) -> None:
        """Clean up temporary files."""
        if self.temp_dir and self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
            LOGGER.debug(f"Cleaned up temp dir: {self.temp_dir}")


class EbookParser(ABC):
    """Abstract base class for ebook parsers."""

    @abstractmethod
    def parse(self, path: str | Path) -> ParsedEbook:
        """Parse an ebook file and return its content."""
        pass

    @abstractmethod
    def can_parse(self, path: str | Path) -> bool:
        """Check if this parser can handle the given file."""
        pass


class EpubParser(EbookParser):
    """Parser for ePub format ebooks."""

    SUPPORTED_EXTENSIONS = {".epub"}

    def __init__(self):
        self.ns = {
            "opf": "http://www.idpf.org/2007/opf",
            "dc": "http://purl.org/dc/elements/1.1/",
            "ncx": "http://www.daisy.org/z3986/2005/ncx/",
        }

    def can_parse(self, path: str | Path) -> bool:
        """Check if file is an ePub."""
        return Path(path).suffix.lower() == ".epub"

    def parse(self, path: str | Path) -> ParsedEbook:
        """Parse an ePub file."""
        path = Path(path)
        LOGGER.info(f"Parsing ePub: {path}")

        temp_dir = Path(tempfile.mkdtemp(prefix="cleanpages_"))

        try:
            with zipfile.ZipFile(path, "r") as zf:
                zf.extractall(temp_dir)

            container_path = temp_dir / "META-INF" / "container.xml"
            if not container_path.exists():
                raise ValueError("Invalid ePub: missing container.xml")

            container = self._parse_container(container_path)
            opf_path = temp_dir / container["rootfile_path"]
            opf_data = self._parse_opf(opf_path)

            content_dir = opf_path.parent

            for item_id, item in opf_data["manifest"].items():
                item_path = content_dir / item["href"]
                if item_path.exists():
                    if item["media_type"].startswith("image/"):
                        self._extract_image(item_path, item_id, opf_data)
                    elif item["media_type"] == "text/css":
                        self._extract_style(item_path, item_id, opf_data)
                    elif item["media_type"] in (
                        "application/xhtml+xml",
                        "application/html+xml",
                        "text/html",
                    ):
                        self._extract_html(item_path, item_id, opf_data, content_dir)
                    else:
                        self._extract_other(item_path, item_id, opf_data)

            spine_order = opf_data["spine"]

            chapters: list[ParsedChapter] = []
            for i, item_id in enumerate(spine_order):
                if item_id in opf_data["content_files"]:
                    chapter_data = opf_data["content_files"][item_id]
                    soup = BeautifulSoup(chapter_data["content"], "html.parser")

                    title = self._extract_title(soup, chapter_data["href"])

                    chapters.append(
                        ParsedChapter(
                            id=item_id,
                            title=title,
                            content=soup,
                            order=i,
                            source_file=chapter_data["href"],
                        )
                    )

            return ParsedEbook(
                title=opf_data["metadata"].get("title", path.stem),
                author=opf_data["metadata"].get("creator", "Unknown"),
                format="epub",
                chapters=chapters,
                metadata=opf_data["metadata"],
                images=opf_data["images"],
                styles=opf_data["styles"],
                other_files=opf_data["other_files"],
                temp_dir=temp_dir,
            )

        except Exception as e:
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
            raise ValueError(f"Failed to parse ePub: {e}") from e

    def _parse_container(self, container_path: Path) -> dict:
        """Parse container.xml to find rootfile."""
        tree = etree.parse(str(container_path))
        rootfiles = tree.findall(".//{http://www.idpf.org/2007/opf}rootfile")

        if not rootfiles:
            rootfiles = tree.findall(".//rootfile")

        for rootfile in rootfiles:
            return {"rootfile_path": rootfile.get("full-path")}

        raise ValueError("No rootfile found in container.xml")

    def _parse_opf(self, opf_path: Path) -> dict:
        """Parse OPF file for metadata and content."""
        tree = etree.parse(str(opf_path))
        root = tree.getroot()

        nsmap = {k: v for k, v in root.nsmap.items() if k}
        nsmap["opf"] = "http://www.idpf.org/2007/opf"
        nsmap["dc"] = "http://purl.org/dc/elements/1.1/"

        metadata_elem = root.find(".//{http://purl.org/dc/elements/1.1/}metadata")
        if metadata_elem is None:
            metadata_elem = root.find(".//{http://www.idpf.org/2007/opf}metadata")

        metadata = {}
        if metadata_elem is not None:
            for child in metadata_elem:
                tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                if child.text:
                    metadata[tag] = child.text.strip()

        manifest = {}
        manifest_elem = root.find(".//{http://www.idpf.org/2007/opf}manifest")
        if manifest_elem is None:
            manifest_elem = root.find(".//manifest")

        if manifest_elem is not None:
            for item in manifest_elem:
                item_id = item.get("id")
                if item_id:
                    manifest[item_id] = {
                        "href": item.get("href", ""),
                        "media_type": item.get("media-type", ""),
                        "properties": item.get("properties", ""),
                    }

        spine = []
        spine_elem = root.find(".//{http://www.idpf.org/2007/opf}spine")
        if spine_elem is None:
            spine_elem = root.find(".//spine")

        if spine_elem is not None:
            for itemref in spine_elem:
                item_id = itemref.get("idref")
                if item_id:
                    spine.append(item_id)

        content_files: dict[str, dict] = {}
        images: dict[str, bytes] = {}
        styles: dict[str, bytes] = {}
        other_files: dict[str, bytes] = {}

        return {
            "metadata": metadata,
            "manifest": manifest,
            "spine": spine,
            "content_files": content_files,
            "images": images,
            "styles": styles,
            "other_files": other_files,
        }

    def _extract_html(
        self, path: Path, item_id: str, opf_data: dict, content_dir: Path
    ) -> None:
        """Extract HTML content."""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            opf_data["content_files"][item_id] = {
                "content": content,
                "href": str(path.relative_to(content_dir)),
            }
        except Exception as e:
            LOGGER.warning(f"Failed to extract HTML {item_id}: {e}")

    def _extract_image(self, path: Path, item_id: str, opf_data: dict) -> None:
        """Extract image data."""
        try:
            with open(path, "rb") as f:
                opf_data["images"][item_id] = f.read()
        except Exception as e:
            LOGGER.warning(f"Failed to extract image {item_id}: {e}")

    def _extract_style(self, path: Path, item_id: str, opf_data: dict) -> None:
        """Extract CSS style."""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                opf_data["styles"][item_id] = f.read().encode("utf-8")
        except Exception as e:
            LOGGER.warning(f"Failed to extract style {item_id}: {e}")

    def _extract_other(self, path: Path, item_id: str, opf_data: dict) -> None:
        """Extract other files."""
        try:
            with open(path, "rb") as f:
                opf_data["other_files"][item_id] = f.read()
        except Exception as e:
            LOGGER.warning(f"Failed to extract file {item_id}: {e}")

    def _extract_title(self, soup: BeautifulSoup, href: str) -> str:
        """Extract title from HTML content."""
        title_elem = soup.find("title")
        if title_elem and title_elem.string:
            return title_elem.string.strip()

        h1 = soup.find("h1")
        if h1:
            return h1.get_text(strip=True)

        h2 = soup.find("h2")
        if h2:
            return h2.get_text(strip=True)

        return Path(href).stem.replace("_", " ").replace("-", " ")


class MobiParser(EbookParser):
    """Parser for MOBI/AZW format ebooks."""

    SUPPORTED_EXTENSIONS = {".mobi", ".azw", ".azw3", ".azw4"}

    def __init__(self):
        self.epub_parser = EpubParser()

    def can_parse(self, path: str | Path) -> bool:
        """Check if file is a MOBI/AZW format."""
        ext = Path(path).suffix.lower()
        return ext in self.SUPPORTED_EXTENSIONS

    def parse(self, path: str | Path) -> ParsedEbook:
        """Parse MOBI/AZW file by converting to ePub first."""
        path = Path(path)
        LOGGER.info(f"Parsing MOBI/AZW: {path}")

        if MOBIPARSE_AVAILABLE:
            return self._parse_with_mobi(path)
        else:
            LOGGER.warning("mobi library not available, MOBI parsing may be limited")
            raise ValueError(
                "MOBI parsing requires the mobi library. Install with: pip install mobi"
            )

    def _parse_with_mobi(self, path: Path) -> ParsedEbook:
        """Parse MOBI using the mobi library."""
        try:
            import mobi

            temp_dir = Path(tempfile.mkdtemp(prefix="cleanpages_mobi_"))
            mobi.extract(str(path), str(temp_dir))

            html_files = list(temp_dir.rglob("*.html")) + list(
                temp_dir.rglob("*.xhtml")
            )

            if html_files:
                epub_path = temp_dir / "output.epub"
                if not epub_path.exists():
                    raise ValueError("MOBI extraction did not produce ePub")

                ebook = self.epub_parser.parse(epub_path)
                ebook.format = path.suffix.lower().lstrip(".")
                return ebook
            else:
                raise ValueError("No HTML content found in MOBI")

        except Exception as e:
            raise ValueError(f"Failed to parse MOBI: {e}") from e


class PdfParser(EbookParser):
    """Parser for PDF format ebooks (basic support)."""

    SUPPORTED_EXTENSIONS = {".pdf"}

    def can_parse(self, path: str | Path) -> bool:
        """Check if file is a PDF."""
        return Path(path).suffix.lower() == ".pdf"

    def parse(self, path: str | Path) -> ParsedEbook:
        """Parse PDF file (basic text extraction)."""
        path = Path(path)
        LOGGER.info(f"Parsing PDF: {path}")

        try:
            import PyPDF2

            with open(path, "rb") as f:
                reader = PyPDF2.PdfReader(f)

                metadata = {}
                if reader.metadata:
                    metadata = {k: str(v) for k, v in reader.metadata.items()}

                chapters: list[ParsedChapter] = []
                for i, page in enumerate(reader.pages):
                    text = page.extract_text()
                    if text:
                        soup = BeautifulSoup(f"<div>{text}</div>", "html.parser")
                        chapters.append(
                            ParsedChapter(
                                id=f"page_{i}",
                                title=f"Page {i + 1}",
                                content=soup,
                                order=i,
                            )
                        )

                return ParsedEbook(
                    title=metadata.get("title", path.stem),
                    author=metadata.get("author", "Unknown"),
                    format="pdf",
                    chapters=chapters,
                    metadata=metadata,
                )

        except ImportError:
            raise ValueError(
                "PDF parsing requires PyPDF2. Install with: pip install PyPDF2"
            )
        except Exception as e:
            raise ValueError(f"Failed to parse PDF: {e}") from e


class ParserFactory:
    """Factory for creating ebook parsers."""

    def __init__(self):
        self.parsers: list[EbookParser] = [
            EpubParser(),
            MobiParser(),
            PdfParser(),
        ]

    def get_parser(self, path: str | Path) -> Optional[EbookParser]:
        """Get appropriate parser for a file."""
        path = Path(path)
        for parser in self.parsers:
            if parser.can_parse(path):
                return parser
        return None

    def parse(self, path: str | Path) -> ParsedEbook:
        """Parse a file using the appropriate parser."""
        parser = self.get_parser(path)
        if parser is None:
            raise ValueError(f"Unsupported ebook format: {path}")
        return parser.parse(path)
