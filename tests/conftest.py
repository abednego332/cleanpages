"""Test fixtures and configuration for CleanPages tests."""

import pytest
import tempfile
from pathlib import Path


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_epub_path(temp_dir):
    """Create a minimal ePub file for testing."""
    import zipfile

    epub_path = temp_dir / "sample.epub"

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr(
            "mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED
        )
        zf.writestr(
            "META-INF/container.xml",
            """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>""",
        )
        zf.writestr(
            "OEBPS/content.opf",
            """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:identifier id="uid">test-book</dc:identifier>
        <dc:title>Test Book</dc:title>
        <dc:creator>Test Author</dc:creator>
        <dc:language>en</dc:language>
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
            """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Chapter 1</title></head>
<body>
    <h1>Chapter 1: The Beginning</h1>
    <p>This is the content of chapter 1.</p>
</body>
</html>""",
        )

    return epub_path


@pytest.fixture
def epub_with_ads(temp_dir):
    """Create an ePub file with ad elements for testing."""
    import zipfile

    epub_path = temp_dir / "with_ads.epub"

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr(
            "mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED
        )
        zf.writestr(
            "META-INF/container.xml",
            """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>""",
        )
        zf.writestr(
            "OEBPS/content.opf",
            """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:identifier id="uid">test-ads</dc:identifier>
        <dc:title>Book With Ads</dc:title>
        <dc:creator>Test Author</dc:creator>
        <dc:language>en</dc:language>
    </metadata>
    <manifest>
        <item id="ch1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
        <item id="ad1" href="ad_page.xhtml" media-type="application/xhtml+xml"/>
    </manifest>
    <spine>
        <itemref idref="ch1"/>
        <itemref idref="ad1"/>
    </spine>
</package>""",
        )
        zf.writestr(
            "OEBPS/chapter1.xhtml",
            """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Chapter 1</title></head>
<body>
    <h1>Chapter 1: Real Content</h1>
    <p>This is legitimate book content without ads.</p>
    <div class="advertisement">
        <p>Buy now at example.com!</p>
    </div>
    <p>More real content after the ad.</p>
</body>
</html>""",
        )
        zf.writestr(
            "OEBPS/ad_page.xhtml",
            """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Advertisement</title></head>
<body>
    <div id="google_ads">
        <p>SPONSORED</p>
    </div>
</body>
</html>""",
        )

    return epub_path


@pytest.fixture
def config_file(temp_dir):
    """Create a test configuration file."""
    import yaml

    config_path = temp_dir / "test_config.yaml"
    config = {
        "ad_domains": ["test-ad.com", "example-ads.net"],
        "ad_patterns": [r"special-ad", r"promo"],
        "ad_classes": ["test-ad", "promotion"],
        "ad_ids": ["test-ad-id"],
        "remove_interstitial_pages": True,
        "remove_sponsored_content": True,
        "min_ad_image_width": 200,
        "min_ad_image_height": 50,
        "output_dir": str(temp_dir / "output"),
        "overwrite": False,
    }

    with open(config_path, "w") as f:
        yaml.dump(config, f)

    return config_path
