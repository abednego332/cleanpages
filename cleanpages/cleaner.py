"""Cleaner module for removing ads from ebook content."""

from __future__ import annotations

import logging
from typing import Optional
from bs4 import BeautifulSoup, Tag, NavigableString

from cleanpages.utils import CleanPagesConfig
from cleanpages.detector import AdDetector, AdMatch, DetectionResult

LOGGER = logging.getLogger(__name__)


class EbookCleaner:
    """Removes ads from ebook content."""

    def __init__(
        self,
        config: Optional[CleanPagesConfig] = None,
        detector: Optional[AdDetector] = None,
    ):
        self.config = config or CleanPagesConfig.default()
        self.detector = detector or AdDetector(self.config)

    def clean(self, ebook) -> tuple:
        """Clean ads from an ebook.

        Returns:
            Tuple of (cleaned_ebook, DetectionResult)
        """
        LOGGER.info("Starting ebook cleaning process")

        detection_result = self.detector.detect(ebook)

        chapters_cleaned = 0

        for chapter in ebook.chapters:
            original_count = len(detection_result.matches)
            self._clean_chapter(chapter, detection_result)

            if len(detection_result.matches) > original_count:
                chapters_cleaned += 1

        LOGGER.info(
            f"Cleaning complete. "
            f"Removed {detection_result.estimated_ads_removed} ad elements "
            f"from {chapters_cleaned} chapters"
        )

        return ebook, detection_result

    def _clean_chapter(self, chapter, detection_result: DetectionResult) -> None:
        """Clean ads from a single chapter."""
        soup = chapter.content
        matches_to_remove: list[AdMatch] = []

        for match in detection_result.matches:
            if match.chapter_id == chapter.id:
                if self._is_element_valid(match.element):
                    matches_to_remove.append(match)

        for match in matches_to_remove:
            self._remove_element(match.element, match.match_type)
            detection_result.matches.remove(match)

        chapter.content = soup

    def _is_element_valid(self, element) -> bool:
        """Check if element is still valid and can be removed."""
        if element is None:
            return False

        try:
            if not hasattr(element, "name") or element.name is None:
                return False
        except Exception:
            return False

        return True

    def _remove_element(self, element: BeautifulSoup, match_type: str) -> None:
        """Remove an element from the DOM."""
        try:
            if match_type == "interstitial_page":
                self._remove_element_and_parent(element)
            elif element.name == "body":
                element.decompose()
            else:
                element.decompose()

            LOGGER.debug(f"Removed element of type: {match_type}")

        except Exception as e:
            LOGGER.warning(f"Failed to remove element: {e}")

    def _remove_element_and_parent(self, element: BeautifulSoup) -> None:
        """Remove element along with unnecessary parent wrappers."""
        current = element

        while current:
            parent = current.parent

            if parent and parent.name in ("div", "span", "section", "article"):
                if self._is_wrapper_only(parent, current):
                    current.unwrap()
                else:
                    current.decompose()
                    break
            else:
                current.decompose()
                break

            current = parent

    def _is_wrapper_only(self, parent: Tag, child: Tag) -> bool:
        """Check if parent is just a wrapper around the child."""
        if not parent.children:
            return True

        children = [c for c in parent.children if isinstance(c, (Tag, NavigableString))]
        if len(children) == 1 and children[0] == child:
            return True

        return False

    def clean_specific_patterns(
        self,
        ebook,
        patterns: list[str],
        pattern_type: str = "class",
    ) -> int:
        """Clean elements matching specific patterns.

        Returns:
            Number of elements removed
        """
        removed_count = 0

        for chapter in ebook.chapters:
            soup = chapter.content

            if pattern_type == "class":
                for pattern in patterns:
                    elements = soup.find_all(
                        class_=lambda c: c and pattern in c.lower()
                    )
                    for elem in elements:
                        elem.decompose()
                        removed_count += 1

            elif pattern_type == "id":
                for pattern in patterns:
                    elements = soup.find_all(id=lambda i: i and pattern in i.lower())
                    for elem in elements:
                        elem.decompose()
                        removed_count += 1

            elif pattern_type == "text":
                for pattern in patterns:
                    import re

                    regex = re.compile(pattern, re.IGNORECASE)
                    elements = soup.find_all(string=regex)
                    for elem in elements:
                        parent = elem.parent
                        if parent:
                            parent.decompose()
                            removed_count += 1

            chapter.content = soup

        LOGGER.info(f"Cleaned {removed_count} elements matching specific patterns")
        return removed_count

    def remove_interstitial_pages(self, ebook) -> list[str]:
        """Remove pages/chapters that are primarily interstitial ads.

        Returns:
            List of removed chapter IDs
        """
        removed = []

        chapters_to_keep = []

        for chapter in ebook.chapters:
            if self.detector._is_interstitial_page(chapter.content, chapter):
                removed.append(chapter.id)
                LOGGER.info(f"Removing interstitial page: {chapter.title}")
            else:
                chapters_to_keep.append(chapter)

        ebook.chapters = chapters_to_keep
        return removed

    def remove_ad_images(self, ebook) -> int:
        """Remove images that appear to be ads.

        Returns:
            Number of images removed
        """
        removed_count = 0

        for chapter in ebook.chapters:
            soup = chapter.content

            images = soup.find_all("img")
            for img in images:
                if self._is_ad_image(img):
                    img.decompose()
                    removed_count += 1

            figure_elements = soup.find_all("figure")
            for figure in figure_elements:
                if self._check_ad_classes(figure) or self._check_ad_ids(figure):
                    figure.decompose()
                    removed_count += 1

            chapter.content = soup

        LOGGER.info(f"Removed {removed_count} ad images")
        return removed_count

    def _is_ad_image(self, img: Tag) -> bool:
        """Check if an image is an ad."""
        src = img.get("src", "").lower()
        alt = img.get("alt", "").lower()
        classes = img.get("class", [])

        if isinstance(classes, str):
            classes = classes.split()

        ad_keywords = ["ad", "advertisement", "banner", "sponsor", "promo"]

        for keyword in ad_keywords:
            if keyword in src or keyword in alt:
                return True
            for cls in classes:
                if keyword in cls.lower():
                    return True

        return False

    def _check_ad_classes(self, element: Tag) -> bool:
        """Check if element has ad-related classes."""
        classes = element.get("class", [])
        if isinstance(classes, str):
            classes = classes.split()

        ad_keywords = ["ad", "advertisement", "banner", "sponsor", "promo"]

        for cls in classes:
            for keyword in ad_keywords:
                if keyword in cls.lower():
                    return True

        return False

    def _check_ad_ids(self, element: Tag) -> bool:
        """Check if element has ad-related ID."""
        element_id = element.get("id", "").lower()

        ad_keywords = ["ad", "advertisement", "banner", "sponsor", "promo"]

        for keyword in ad_keywords:
            if keyword in element_id:
                return True

        return False

    def remove_ad_links(self, ebook) -> int:
        """Remove links pointing to ad domains.

        Returns:
            Number of links removed
        """
        removed_count = 0

        import re

        ad_domains = [
            "doubleclick.net",
            "googlesyndication.com",
            "googleadservices.com",
            "amazon-adsystem.com",
        ]

        patterns = [re.compile(d, re.IGNORECASE) for d in ad_domains]

        for chapter in ebook.chapters:
            soup = chapter.content

            links = soup.find_all("a", href=True)
            for link in links:
                href = link.get("href", "")
                for pattern in patterns:
                    if pattern.search(href):
                        link.decompose()
                        removed_count += 1
                        break

            chapter.content = soup

        LOGGER.info(f"Removed {removed_count} ad links")
        return removed_count

    def remove_sponsored_notices(self, ebook) -> int:
        """Remove sponsored content notices and labels.

        Returns:
            Number of notices removed
        """
        removed_count = 0

        import re

        patterns = [
            r"sponsored",
            r"advertisement",
            r"paid\s+content",
            r"promoted",
            r"brought\s+to\s+you\s+by",
            r"presented\s+by",
        ]

        for chapter in ebook.chapters:
            soup = chapter.content

            for pattern in patterns:
                regex = re.compile(pattern, re.IGNORECASE)

                elements = soup.find_all(class_=lambda c: c and regex.search(str(c)))
                for elem in elements:
                    text = elem.get_text(strip=True).lower()
                    if regex.search(text):
                        elem.decompose()
                        removed_count += 1

                elements = soup.find_all(id=lambda i: i and regex.search(str(i)))
                for elem in elements:
                    text = elem.get_text(strip=True).lower()
                    if regex.search(text):
                        elem.decompose()
                        removed_count += 1

            chapter.content = soup

        LOGGER.info(f"Removed {removed_count} sponsored notices")
        return removed_count

    def remove_empty_elements(self, ebook) -> int:
        """Remove empty or whitespace-only elements.

        Returns:
            Number of elements removed
        """
        removed_count = 0

        for chapter in ebook.chapters:
            soup = chapter.content

            for tag in soup.find_all(True):
                if tag.name in ("script", "style", "head"):
                    continue

                text = tag.get_text(strip=True)
                if not text and not tag.find(["img", "svg", "canvas", "iframe"]):
                    if not tag.get("src") and not tag.get("href"):
                        tag.decompose()
                        removed_count += 1

            chapter.content = soup

        LOGGER.debug(f"Removed {removed_count} empty elements")
        return removed_count
