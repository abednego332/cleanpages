"""Ad detection module using heuristic pattern matching."""

from __future__ import annotations

import re
import logging
from typing import Optional, Callable
from dataclasses import dataclass, field
from bs4 import BeautifulSoup, NavigableString, Comment
from lxml import etree

from cleanpages.utils import CleanPagesConfig

LOGGER = logging.getLogger(__name__)


@dataclass
class AdMatch:
    """Represents a detected ad element."""

    element: BeautifulSoup
    match_type: str
    confidence: float
    reason: str
    chapter_id: Optional[str] = None

    @property
    def is_high_confidence(self) -> bool:
        """Check if match has high confidence."""
        return self.confidence >= 0.8

    @property
    def is_medium_confidence(self) -> bool:
        """Check if match has medium confidence."""
        return 0.5 <= self.confidence < 0.8


@dataclass
class DetectionResult:
    """Result of ad detection in an ebook."""

    matches: list[AdMatch] = field(default_factory=list)
    total_elements_checked: int = 0
    chapters_with_ads: int = 0
    estimated_ads_removed: int = 0

    def get_high_confidence(self) -> list[AdMatch]:
        """Get high confidence matches."""
        return [m for m in self.matches if m.is_high_confidence]

    def get_medium_confidence(self) -> list[AdMatch]:
        """Get medium confidence matches."""
        return [m for m in self.matches if m.is_medium_confidence]

    def get_interstitial_pages(self) -> list[AdMatch]:
        """Get interstitial page matches."""
        return [m for m in self.matches if m.match_type == "interstitial_page"]

    def summary(self) -> str:
        """Get a summary of detection results."""
        high = len(self.get_high_confidence())
        medium = len(self.get_medium_confidence())
        interstitial = len(self.get_interstitial_pages())

        return (
            f"Detection Summary:\n"
            f"  Total elements checked: {self.total_elements_checked}\n"
            f"  High confidence ads: {high}\n"
            f"  Medium confidence ads: {medium}\n"
            f"  Interstitial pages: {interstitial}\n"
            f"  Estimated ads to remove: {self.estimated_ads_removed}"
        )


class AdDetector:
    """Detects ads in ebook content using heuristic patterns."""

    def __init__(self, config: Optional[CleanPagesConfig] = None):
        self.config = config or CleanPagesConfig.default()
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Compile regex patterns for efficiency."""
        self.url_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.config.ad_domains
        ]
        self.text_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in self.config.ad_patterns
        ]

    def detect(self, ebook) -> DetectionResult:
        """Detect ads in an ebook."""
        result = DetectionResult()

        for chapter in ebook.chapters:
            chapter_matches = self._detect_in_chapter(chapter)
            result.matches.extend(chapter_matches)

            if chapter_matches:
                result.chapters_with_ads += 1

        result.estimated_ads_removed = len(result.matches)
        LOGGER.info(
            f"Detection complete: {result.estimated_ads_removed} potential ads found"
        )

        return result

    def _detect_in_chapter(self, chapter) -> list[AdMatch]:
        """Detect ads in a single chapter."""
        matches: list[AdMatch] = []
        soup = chapter.content

        self._remove_comments(soup)
        self._remove_scripts(soup)

        elements = soup.find_all(True)
        result.total_elements_checked += len(elements)

        for element in elements:
            match = self._check_element(element, chapter.id)
            if match:
                matches.append(match)

        if self._is_interstitial_page(soup, chapter):
            matches.append(
                AdMatch(
                    element=soup,
                    match_type="interstitial_page",
                    confidence=0.95,
                    reason="Page contains only ad-related content and no substantial text",
                    chapter_id=chapter.id,
                )
            )

        return matches

    def _remove_comments(self, soup: BeautifulSoup) -> None:
        """Remove HTML comments."""
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            comment.extract()

    def _remove_scripts(self, soup: BeautifulSoup) -> None:
        """Remove script and style elements for cleaner analysis."""
        for tag in soup(["script", "style", "noscript"]):
            tag.extract()

    def _check_element(
        self, element: BeautifulSoup, chapter_id: str
    ) -> Optional[AdMatch]:
        """Check a single element for ad patterns."""

        if element.name in ("script", "style", "head", "meta", "link"):
            return None

        if self._check_ad_classes(element):
            return AdMatch(
                element=element,
                match_type="ad_class",
                confidence=0.9,
                reason="Element has ad-related class name",
                chapter_id=chapter_id,
            )

        if self._check_ad_ids(element):
            return AdMatch(
                element=element,
                match_type="ad_id",
                confidence=0.9,
                reason="Element has ad-related ID",
                chapter_id=chapter_id,
            )

        if self._check_ad_images(element):
            return AdMatch(
                element=element,
                match_type="ad_image",
                confidence=0.85,
                reason="Image matches ad criteria",
                chapter_id=chapter_id,
            )

        if self._check_ad_links(element):
            return AdMatch(
                element=element,
                match_type="ad_link",
                confidence=0.7,
                reason="Link points to known ad domain",
                chapter_id=chapter_id,
            )

        if self._check_ad_text(element):
            return AdMatch(
                element=element,
                match_type="ad_text",
                confidence=0.6,
                reason="Text contains ad-related patterns",
                chapter_id=chapter_id,
            )

        if self._check_sponsored_content(element):
            return AdMatch(
                element=element,
                match_type="sponsored_content",
                confidence=0.75,
                reason="Element appears to be sponsored content",
                chapter_id=chapter_id,
            )

        return None

    def _check_ad_classes(self, element: BeautifulSoup) -> bool:
        """Check if element has ad-related classes."""
        classes = element.get("class", [])
        if isinstance(classes, str):
            classes = classes.split()

        for cls in classes:
            cls_lower = cls.lower()
            if cls_lower in self.config.ad_classes:
                return True

            for ad_class in self.config.ad_classes:
                if ad_class in cls_lower:
                    return True

        return False

    def _check_ad_ids(self, element: BeautifulSoup) -> bool:
        """Check if element has ad-related ID."""
        element_id = element.get("id", "")
        if not element_id:
            return False

        element_id_lower = element_id.lower()

        if element_id_lower in self.config.ad_ids:
            return True

        for ad_id in self.config.ad_ids:
            if ad_id in element_id_lower:
                return True

        return False

    def _check_ad_images(self, element: BeautifulSoup) -> bool:
        """Check if element is an ad image."""
        if element.name == "img":
            img = element
        else:
            img = element.find("img")

        if not img:
            return False

        src = img.get("src", "")
        alt = img.get("alt", "")

        for pattern in self.text_patterns:
            if pattern.search(src) or pattern.search(alt):
                return True

        width = img.get("width", "")
        height = img.get("height", "")

        try:
            if width and int(width) < self.config.min_ad_image_width:
                return True
            if height and int(height) < self.config.min_ad_image_height:
                return True
        except (ValueError, TypeError):
            pass

        if self._is_full_width_element(element):
            parent = element.parent
            if parent and parent.name in ("div", "section", "article"):
                text_length = len(element.get_text(strip=True))
                if text_length < 50:
                    return True

        return False

    def _check_ad_links(self, element: BeautifulSoup) -> bool:
        """Check if element contains links to ad domains."""
        links = element.find_all("a", href=True)

        for link in links:
            href = link.get("href", "")

            for pattern in self.url_patterns:
                if pattern.search(href):
                    return True

            for pattern in self.text_patterns:
                if pattern.search(href):
                    return True

        return False

    def _check_ad_text(self, element: BeautifulSoup) -> bool:
        """Check if element text contains ad patterns."""
        text = element.get_text(strip=True)

        for pattern in self.text_patterns:
            if pattern.search(text):
                return True

        return False

    def _check_sponsored_content(self, element: BeautifulSoup) -> bool:
        """Check for sponsored content patterns."""
        text = element.get_text(strip=True).lower()

        sponsor_patterns = [
            r"^sponsored$",
            r"^advertisement$",
            r"paid\s+content",
            r"promoted\s+content",
            r"brought\s+to\s+you\s+by",
            r"presented\s+by",
        ]

        for pattern in sponsor_patterns:
            if re.match(pattern, text, re.IGNORECASE):
                return True

        return False

    def _is_full_width_element(self, element: BeautifulSoup) -> bool:
        """Check if element appears to be a full-width banner."""
        style = element.get("style", "")

        if "width: 100%" in style or "width:100%" in style:
            return True

        return False

    def _is_interstitial_page(self, soup: BeautifulSoup, chapter) -> bool:
        """Check if a chapter/page is an interstitial ad page."""
        if not self.config.remove_interstitial_pages:
            return False

        text_content = soup.get_text(strip=True)
        text_length = len(text_content)

        if text_length < 100:
            images = soup.find_all("img")
            if images:
                return True

        heading = soup.find(["h1", "h2", "h3"])
        if heading:
            heading_text = heading.get_text(strip=True).lower()
            for pattern in self.text_patterns:
                if pattern.search(heading_text):
                    return True

        links = soup.find_all("a")
        ad_link_count = 0
        for link in links:
            href = link.get("href", "")
            for pattern in self.url_patterns:
                if pattern.search(href):
                    ad_link_count += 1

        if ad_link_count >= 2:
            return True

        if self._check_ad_classes(soup) or self._check_ad_ids(soup):
            return True

        return False

    def add_custom_pattern(
        self,
        pattern: str,
        pattern_type: str = "class",
        confidence: float = 0.7,
    ) -> None:
        """Add a custom detection pattern."""
        if pattern_type == "class":
            self.config.ad_classes.append(pattern)
        elif pattern_type == "id":
            self.config.ad_ids.append(pattern)
        elif pattern_type == "domain":
            self.config.ad_domains.append(pattern)
        elif pattern_type == "text":
            self.config.ad_patterns.append(pattern)
            self._compile_patterns()

        LOGGER.debug(
            f"Added custom {pattern_type} pattern: {pattern} (confidence: {confidence})"
        )

    def remove_pattern(
        self,
        pattern: str,
        pattern_type: str = "class",
    ) -> bool:
        """Remove a detection pattern."""
        if pattern_type == "class" and pattern in self.config.ad_classes:
            self.config.ad_classes.remove(pattern)
            return True
        elif pattern_type == "id" and pattern in self.config.ad_ids:
            self.config.ad_ids.remove(pattern)
            return True
        elif pattern_type == "domain" and pattern in self.config.ad_domains:
            self.config.ad_domains.remove(pattern)
            return True
        elif pattern_type == "text" and pattern in self.config.ad_patterns:
            self.config.ad_patterns.remove(pattern)
            self._compile_patterns()
            return True

        return False
