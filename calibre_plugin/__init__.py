"""CleanPages Calibre Plugin - Ad removal for Calibre library."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from calibre.customize import FileTypePlugin, EditBookTool, PLUGIN_ICONS
from calibre.utils.config import config_dir

if TYPE_CHECKING:
    from calibre.ebooks.oeb.polish.container import OEBBooksContainer

LOGGER = logging.getLogger(__name__)


class CleanPagesPlugin(FileTypePlugin):
    """Calibre plugin to remove ads from ebooks during conversion/import."""

    name = "CleanPages"
    description = "Remove advertisements from ebooks"
    supported_platforms = ["linux", "windows", "macos"]
    author = "CleanPages Team"
    version = (0, 1, 0)
    minimum_calibre_version = (5, 0, 0)
    file_types = {"epub", "mobi", "azw", "azw3", "azw4"}
    on_import = True
    on_postprocess = True

    action_type = "Basic"
    icon = None
    supported_formats = {"epub", "mobi", "azw3"}

    def is_customizable(self) -> bool:
        """Return True if this plugin has a customization dialog."""
        return True

    def customization_help(self, gui: bool = False) -> str:
        """Return help text for the customization dialog."""
        return (
            "CleanPages removes advertisements from ebooks.\n\n"
            "Options:\n"
            "  - Remove interstitial ad pages\n"
            "  - Strip ad banners and images\n"
            "  - Remove ad links\n"
            "  - Clean sponsored content notices\n\n"
            "Configuration is loaded from ~/.cleanpages.yaml if present."
        )

    def run(self, path_to_ebook: str) -> str:
        """Process an ebook file during import.

        This is called when books are added to the Calibre library.
        """
        try:
            from cleanpages.parser import ParserFactory
            from cleanpages.detector import AdDetector
            from cleanpages.cleaner import EbookCleaner
            from cleanpages.builder import CalibrePluginBuilder
            from cleanpages.utils import CleanPagesConfig

            LOGGER.info(f"CleanPages: Processing {path_to_ebook}")

            config = CleanPagesConfig.default()

            parser = ParserFactory()
            ebook = parser.parse(path_to_ebook)

            detector = AdDetector(config)
            result = detector.detect(ebook)

            if result.estimated_ads_removed == 0:
                LOGGER.info(f"CleanPages: No ads found in {path_to_ebook}")
                return path_to_ebook

            LOGGER.info(
                f"CleanPages: Found {result.estimated_ads_removed} potential ads"
            )

            cleaner = EbookCleaner(config, detector)
            cleaned_ebook, _ = cleaner.clean(ebook)

            builder = CalibrePluginBuilder()
            output_path = builder.build_in_place(path_to_ebook, cleaned_ebook)

            LOGGER.info(f"CleanPages: Successfully cleaned {path_to_ebook}")

            return str(output_path)

        except Exception as e:
            LOGGER.error(f"CleanPages: Failed to process {path_to_ebook}: {e}")
            return path_to_ebook

    def postprocess_book(
        self, path_to_ebook: str, metadata: dict, dict_options: dict
    ) -> str:
        """Postprocess a book after conversion.

        This is called after calibre-convert finishes.
        """
        return self.run(path_to_ebook)


class CleanPagesEditPlugin(EditBookTool):
    """Calibre Edit Book tool integration for CleanPages."""

    name = "CleanPages Editor"
    description = "Remove ads from the currently open book"
    action_type = "Current"
    icon = None

    def register_listener(self, gui, action):
        """Register to receive events when books are opened in the editor."""
        pass

    def action_group(self):
        """Return the action group this tool belongs to."""
        return "tools"


def get_icon() -> str:
    """Get the plugin icon path."""
    return None
