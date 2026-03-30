"""Builder module for creating clean ebook files."""

from __future__ import annotations

import os
import zipfile
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime
import tempfile
import shutil

from lxml import etree

LOGGER = logging.getLogger(__name__)


class EbookBuilder:
    """Builds clean ebook files from parsed content."""

    def __init__(self):
        self.epub_namespace = "http://www.idpf.org/2007/opf"
        self.dc_namespace = "http://purl.org/dc/elements/1.1/"

    def build(
        self,
        ebook,
        output_path: str | Path,
        format: str = "epub",
    ) -> Path:
        """Build an ebook file from parsed content.

        Args:
            ebook: ParsedEbook object with cleaned content
            output_path: Path to write the output file
            format: Output format (currently only epub is fully supported)

        Returns:
            Path to the created file
        """
        output_path = Path(output_path)

        if format.lower() == "epub":
            return self._build_epub(ebook, output_path)
        else:
            raise ValueError(f"Unsupported output format: {format}")

    def _build_epub(
        self,
        ebook,
        output_path: Path,
    ) -> Path:
        """Build an ePub file from parsed content."""
        LOGGER.info(f"Building ePub: {output_path}")

        temp_dir = Path(tempfile.mkdtemp(prefix="cleanpages_build_"))

        try:
            mimetype_content = b"application/epub+zip"
            (temp_dir / "mimetype").write_bytes(mimetype_content)

            meta_inf_dir = temp_dir / "META-INF"
            meta_inf_dir.mkdir(parents=True)

            self._write_container_xml(meta_inf_dir)

            oebps_dir = temp_dir / "OEBPS"
            oebps_dir.mkdir(parents=True)

            content_files = self._write_content_files(oebps_dir, ebook)

            images_dir = oebps_dir / "images"
            images_dir.mkdir(exist_ok=True)
            for img_id, img_data in ebook.images.items():
                img_path = images_dir / f"{img_id}.img"
                img_path.write_bytes(img_data)

            styles_dir = oebps_dir / "styles"
            styles_dir.mkdir(exist_ok=True)
            for style_id, style_data in ebook.styles.items():
                if isinstance(style_data, bytes):
                    style_data = style_data.decode("utf-8", errors="ignore")
                style_path = styles_dir / f"{style_id}.css"
                style_path.write_text(style_data)

            self._write_content_opf(oebps_dir, ebook, content_files)

            self._write_toc_ncx(oebps_dir, ebook, content_files)

            self._write_nav_xhtml(oebps_dir, ebook, content_files)

            with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
                self._add_to_epub(
                    zf, temp_dir / "mimetype", compress_type=zipfile.ZIP_STORED
                )

                for root, dirs, files in os.walk(temp_dir):
                    for file in files:
                        file_path = Path(root) / file
                        arcname = file_path.relative_to(temp_dir)

                        if str(arcname) == "mimetype":
                            continue

                        compress_type = zipfile.ZIP_DEFLATED
                        if file.endswith((".png", ".jpg", ".jpeg", ".gif", ".css")):
                            compress_type = zipfile.ZIP_DEFLATED

                        self._add_to_epub(zf, file_path, str(arcname), compress_type)

            LOGGER.info(f"Successfully built ePub: {output_path}")
            return output_path

        finally:
            if temp_dir.exists():
                shutil.rmtree(temp_dir)

    def _add_to_epub(
        self,
        zf: zipfile.ZipFile,
        file_path: Path,
        arcname: Optional[str] = None,
        compress_type: int = zipfile.ZIP_DEFLATED,
    ) -> None:
        """Add a file to the epub zip archive."""
        if arcname is None:
            arcname = str(file_path.relative_to(file_path.parent.parent))

        zf.write(file_path, arcname=arcname, compress_type=compress_type)

    def _write_container_xml(self, meta_inf_dir: Path) -> None:
        """Write the container.xml file."""
        container_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>
"""
        (meta_inf_dir / "container.xml").write_text(container_xml, encoding="utf-8")

    def _write_content_files(self, oebps_dir: Path, ebook) -> dict[str, dict]:
        """Write chapter content files."""
        content_files: dict[str, dict] = {}

        for i, chapter in enumerate(ebook.chapters):
            chapter_id = f"chapter_{i + 1}"
            chapter_href = f"chapter_{i + 1}.xhtml"
            chapter_path = oebps_dir / chapter_href

            html_content = self._generate_chapter_xhtml(chapter, ebook)
            chapter_path.write_text(html_content, encoding="utf-8")

            content_files[chapter_id] = {
                "href": chapter_href,
                "title": chapter.title,
                "content": html_content,
            }

        return content_files

    def _generate_chapter_xhtml(self, chapter, ebook) -> str:
        """Generate XHTML content for a chapter."""
        html = chapter.content.prettify()

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
    <title>{self._escape_xml(chapter.title)}</title>
    <link rel="stylesheet" type="text/css" href="styles/style.css"/>
    <meta charset="UTF-8"/>
</head>
<body>
{html}
</body>
</html>
"""

    def _escape_xml(self, text: str) -> str:
        """Escape special XML characters."""
        text = text.replace("&", "&amp;")
        text = text.replace("<", "&lt;")
        text = text.replace(">", "&gt;")
        text = text.replace('"', "&quot;")
        text = text.replace("'", "&apos;")
        return text

    def _write_content_opf(
        self,
        oebps_dir: Path,
        ebook,
        content_files: dict,
    ) -> None:
        """Write the content.opf package file."""
        manifest_items = []
        manifest_items.append(
            '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        )
        manifest_items.append(
            '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        )
        manifest_items.append(
            '    <item id="css" href="styles/style.css" media-type="text/css"/>'
        )

        for img_id in ebook.images:
            manifest_items.append(
                f'    <item id="{img_id}" href="images/{img_id}.img" media-type="image/*"/>'
            )

        for i, (chapter_id, chapter_data) in enumerate(content_files.items()):
            manifest_items.append(
                f'    <item id="{chapter_id}" href="{chapter_data["href"]}" '
                f'media-type="application/xhtml+xml"/>'
            )

        manifest = "\n".join(manifest_items)

        spine_items = []
        for i, chapter_id in enumerate(content_files):
            spine_items.append(f'    <itemref idref="{chapter_id}"/>')
        spine = "\n".join(spine_items)

        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")

        opf_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:identifier id="uid">{ebook.metadata.get("identifier", "cleanpages-" + now)}</dc:identifier>
        <dc:title>{self._escape_xml(ebook.title)}</dc:title>
        <dc:creator>{self._escape_xml(ebook.author)}</dc:creator>
        <dc:language>{ebook.metadata.get("language", "en")}</dc:language>
        <meta property="dcterms:modified">{now}</meta>
    </metadata>
    <manifest>
{manifest}
    </manifest>
    <spine toc="ncx">
{spine}
    </spine>
</package>
"""
        (oebps_dir / "content.opf").write_text(opf_content, encoding="utf-8")

    def _write_toc_ncx(
        self,
        oebps_dir: Path,
        ebook,
        content_files: dict,
    ) -> None:
        """Write the TOC NCX file for ePub 2.0 compatibility."""
        nav_points = []
        for i, (chapter_id, chapter_data) in enumerate(content_files.items()):
            nav_point = f"""        <navPoint id="navpoint-{i + 1}" playOrder="{i + 1}">
            <navLabel><text>{self._escape_xml(chapter_data["title"])}</text></navLabel>
            <content src="{chapter_data["href"]}"/>
        </navPoint>"""
            nav_points.append(nav_point)

        ncx_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
    <head>
        <meta name="dtb:uid" content="cleanpages"/>
        <meta name="dtb:depth" content="1"/>
        <meta name="dtb:totalPageCount" content="0"/>
        <meta name="dtb:maxPageNumber" content="0"/>
    </head>
    <docTitle><text>{self._escape_xml(ebook.title)}</text></docTitle>
    <navMap>
{"".join(nav_points)}
    </navMap>
</ncx>
"""
        (oebps_dir / "toc.ncx").write_text(ncx_content, encoding="utf-8")

    def _write_nav_xhtml(
        self,
        oebps_dir: Path,
        ebook,
        content_files: dict,
    ) -> None:
        """Write the navigation document (nav.xhtml) for ePub 3.0."""
        nav_items = []
        for i, (chapter_id, chapter_data) in enumerate(content_files.items()):
            nav_items.append(
                f'            <li><a href="{chapter_data["href"]}">'
                f"{self._escape_xml(chapter_data['title'])}</a></li>"
            )

        nav_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head>
    <title>Table of Contents</title>
    <link rel="stylesheet" type="text/css" href="styles/style.css"/>
    <meta charset="UTF-8"/>
</head>
<body>
    <nav epub:type="toc" id="toc">
        <h1>Table of Contents</h1>
        <ol>
{"".join(nav_items)}
        </ol>
    </nav>
</body>
</html>
"""
        (oebps_dir / "nav.xhtml").write_text(nav_content, encoding="utf-8")

    def _write_default_css(self, oebps_dir: Path) -> None:
        """Write default CSS file."""
        css_content = """body {
    font-family: Georgia, serif;
    margin: 5%;
    line-height: 1.6;
}

h1, h2, h3, h4, h5, h6 {
    margin-top: 1.5em;
    margin-bottom: 0.5em;
}

p {
    margin-bottom: 1em;
}

img {
    max-width: 100%;
    height: auto;
}

a {
    color: #0066cc;
    text-decoration: underline;
}
"""
        styles_dir = oebps_dir / "styles"
        styles_dir.mkdir(exist_ok=True)
        (styles_dir / "style.css").write_text(css_content, encoding="utf-8")


class CalibrePluginBuilder(EbookBuilder):
    """Extended builder for Calibre integration."""

    def __init__(self):
        super().__init__()

    def build_in_place(
        self,
        input_path: str | Path,
        ebook,
    ) -> Path:
        """Build ebook and replace original file."""
        input_path = Path(input_path)
        output_path = input_path.with_suffix(".epub")
        return self.build(ebook, output_path, format="epub")
