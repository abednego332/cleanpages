"""CleanPages - Cross-platform ebook ad blocker."""

__version__ = "0.1.0"
__author__ = "CleanPages Team"

from cleanpages.parser import EbookParser
from cleanpages.detector import AdDetector
from cleanpages.cleaner import EbookCleaner
from cleanpages.builder import EbookBuilder

__all__ = [
    "EbookParser",
    "AdDetector",
    "EbookCleaner",
    "EbookBuilder",
]
