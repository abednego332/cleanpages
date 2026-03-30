"""Unit tests for CleanPages."""

import pytest
import tempfile
import zipfile
from pathlib import Path
from bs4 import BeautifulSoup

from cleanpages.utils import CleanPagesConfig
from cleanpages.detector import AdDetector, AdMatch
from cleanpages.cleaner import EbookCleaner


class TestCleanPagesConfig:
    """Tests for CleanPagesConfig."""

    def test_default_config(self):
        """Test default configuration values."""
        config = CleanPagesConfig.default()

        assert config.remove_interstitial_pages is True
        assert config.remove_sponsored_content is True
        assert len(config.ad_domains) > 0
        assert len(config.ad_classes) > 0
        assert len(config.ad_ids) > 0

    def test_config_with_custom_values(self):
        """Test configuration with custom values."""
        config = CleanPagesConfig(
            ad_domains=["custom-ad.com"],
            ad_patterns=[r"custom-pattern"],
            ad_classes=["custom-class"],
            ad_ids=["custom-id"],
            remove_interstitial_pages=False,
            remove_sponsored_content=False,
            min_ad_image_width=400,
            min_ad_image_height=100,
            output_dir="/tmp/output",
            overwrite=True,
        )

        assert "custom-ad.com" in config.ad_domains
        assert r"custom-pattern" in config.ad_patterns
        assert config.remove_interstitial_pages is False

    def test_config_serialization(self, tmp_path):
        """Test configuration file save/load."""
        config = CleanPagesConfig.default()
        config.ad_domains.append("test-domain.com")

        config_path = tmp_path / "test_config.yaml"
        config.to_file(config_path)

        loaded_config = CleanPagesConfig.from_file(config_path)

        assert "test-domain.com" in loaded_config.ad_domains


class TestAdDetector:
    """Tests for AdDetector."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = CleanPagesConfig.default()
        self.detector = AdDetector(self.config)

    def test_detect_ad_class(self):
        """Test detection of elements with ad classes."""
        html = """
        <div class="advertisement">
            <p>Buy now! Special offer!</p>
        </div>
        """
        soup = BeautifulSoup(html, "html.parser")

        ad_div = soup.find("div", class_="advertisement")
        assert ad_div is not None

        match = self.detector._check_ad_classes(ad_div)
        assert match is True

    def test_detect_ad_id(self):
        """Test detection of elements with ad IDs."""
        html = """
        <div id="google_ads">
            <p>Advertisement</p>
        </div>
        """
        soup = BeautifulSoup(html, "html.parser")

        ad_div = soup.find("div", id="google_ads")
        match = self.detector._check_ad_ids(ad_div)

        assert match is True

    def test_detect_sponsored_text(self):
        """Test detection of sponsored content text."""
        html = """
        <p>SPONSORED</p>
        """
        soup = BeautifulSoup(html, "html.parser")

        p = soup.find("p")
        match = self.detector._check_ad_text(p)

        assert match is True

    def test_no_match_on_regular_content(self):
        """Test that regular content is not flagged as ads."""
        html = """
        <div class="chapter">
            <h1>Chapter 1</h1>
            <p>This is the beginning of an exciting story.</p>
        </div>
        """
        soup = BeautifulSoup(html, "html.parser")

        for element in soup.find_all(True):
            if element.name not in ("script", "style", "head"):
                has_ad_class = self.detector._check_ad_classes(element)
                has_ad_id = self.detector._check_ad_ids(element)
                has_ad_text = self.detector._check_ad_text(element)
                assert not has_ad_class and not has_ad_id and not has_ad_text

    def test_add_custom_pattern(self):
        """Test adding custom detection patterns."""
        initial_count = len(self.detector.config.ad_classes)

        self.detector.add_custom_pattern("custom-ad", "class")

        assert "custom-ad" in self.detector.config.ad_classes
        assert len(self.detector.config.ad_classes) == initial_count + 1

    def test_remove_pattern(self):
        """Test removing detection patterns."""
        self.detector.add_custom_pattern("test-pattern", "class")
        assert "test-pattern" in self.detector.config.ad_classes

        result = self.detector.remove_pattern("test-pattern", "class")

        assert result is True
        assert "test-pattern" not in self.detector.config.ad_classes


class TestEbookCleaner:
    """Tests for EbookCleaner."""

    def setup_method(self):
        """Set up test fixtures."""
        self.config = CleanPagesConfig.default()
        self.detector = AdDetector(self.config)
        self.cleaner = EbookCleaner(self.config, self.detector)

    def test_remove_ad_element(self):
        """Test removing an ad element."""
        html = """
        <html>
        <body>
            <div class="content">
                <p>Real content here.</p>
            </div>
            <div class="advertisement">
                <p>Buy now!</p>
            </div>
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        ad_div = soup.find("div", class_="advertisement")
        self.cleaner._remove_element(ad_div, "ad_class")

        assert soup.find("div", class_="advertisement") is None

    def test_remove_interstitial_page(self):
        """Test removing an interstitial ad page."""
        html = """
        <html>
        <body>
            <div class="ad-container">
                <img src="ad-banner.png" alt="Advertisement"/>
            </div>
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        ad_container = soup.find("div", class_="ad-container")
        self.cleaner._remove_element(ad_container, "interstitial_page")

        assert soup.find("div", class_="ad-container") is None

    def test_clean_specific_patterns(self):
        """Test cleaning specific patterns."""

        class MockEbook:
            def __init__(self, html):
                self.chapters = []
                soup = BeautifulSoup(html, "html.parser")
                self.chapters.append(
                    type(
                        "MockChapter",
                        (),
                        {
                            "id": "ch1",
                            "title": "Test",
                            "content": soup,
                            "is_ad": False,
                            "source_file": None,
                        },
                    )()
                )

        html = """
        <html>
        <body>
            <p class="promo">Limited time offer!</p>
            <p class="sponsor">Sponsored content</p>
            <p class="normal">Normal text</p>
        </body>
        </html>
        """
        ebook = MockEbook(html)

        removed = self.cleaner.clean_specific_patterns(
            ebook, ["promo", "sponsor"], "class"
        )

        assert removed >= 2

        for chapter in ebook.chapters:
            assert chapter.content.find("p", class_="promo") is None
            assert chapter.content.find("p", class_="sponsor") is None
            assert chapter.content.find("p", class_="normal") is not None

    def test_remove_empty_elements(self):
        """Test removing empty elements."""

        class MockEbook:
            def __init__(self, html):
                self.chapters = []
                soup = BeautifulSoup(html, "html.parser")
                self.chapters.append(
                    type(
                        "MockChapter",
                        (),
                        {
                            "id": "ch1",
                            "title": "Test",
                            "content": soup,
                            "is_ad": False,
                            "source_file": None,
                        },
                    )()
                )

        html = """
        <html>
        <body>
            <div></div>
            <p>   </p>
            <span>   </span>
            <p>Content here</p>
        </body>
        </html>
        """
        ebook = MockEbook(html)

        removed = self.cleaner.remove_empty_elements(ebook)

        assert removed >= 2


class TestUtilities:
    """Tests for utility functions."""

    def test_is_ebook(self, tmp_path):
        """Test ebook file detection."""
        from cleanpages.utils import is_ebook

        epub_file = tmp_path / "test.epub"
        epub_file.touch()

        txt_file = tmp_path / "test.txt"
        txt_file.touch()

        assert is_ebook(epub_file) is True
        assert is_ebook(txt_file) is False

    def test_safe_filename(self):
        """Test filename sanitization."""
        from cleanpages.utils import safe_filename

        assert safe_filename("Normal Title") == "Normal Title"
        assert (
            safe_filename("Title with <invalid> chars") == "Title with _invalid_ chars"
        )
        assert safe_filename("  spaces  ") == "spaces"
        assert safe_filename("a" * 300) == "a" * 255

    def test_get_output_path(self, tmp_path):
        """Test output path generation."""
        from cleanpages.utils import get_output_path

        input_path = tmp_path / "input.epub"
        input_path.touch()

        output = get_output_path(input_path, tmp_path)

        assert output == tmp_path / "input_clean.epub"

        existing = tmp_path / "input_clean.epub"
        existing.touch()

        output = get_output_path(input_path, tmp_path)
        assert "input_clean_" in output.name
        assert output.suffix == ".epub"


class TestEpubStructure:
    """Tests for ePub structure handling."""

    def test_epub_parsing(self, tmp_path):
        """Test basic ePub file structure parsing."""
        epub_path = tmp_path / "test.epub"

        with zipfile.ZipFile(epub_path, "w") as zf:
            zf.writestr(
                "mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED
            )
            zf.writestr(
                "META-INF/container.xml",
                """<?xml version="1.0"?>
<container version="1.0">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>""",
            )
            zf.writestr(
                "OEBPS/content.opf",
                """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
    <metadata>
        <dc:title xmlns:dc="http://purl.org/dc/elements/1.1/">Test Book</dc:title>
        <dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/">Test Author</dc:creator>
    </metadata>
    <manifest>
        <item id="ch1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
    </manifest>
    <spine>
        <itemref idref="ch1"/>
    </spine>
</package>""",
            )
            zf.writestr(
                "OEBPS/chapter1.xhtml",
                """<?xml version="1.0"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<body>
    <h1>Chapter 1</h1>
    <p>Content here.</p>
</body>
</html>""",
            )

        from cleanpages.parser import EpubParser

        parser = EpubParser()
        assert parser.can_parse(epub_path) is True

        ebook = parser.parse(epub_path)

        assert ebook.title == "Test Book"
        assert ebook.author == "Test Author"
        assert ebook.format == "epub"
        assert len(ebook.chapters) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
