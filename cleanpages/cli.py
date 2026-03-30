"""CleanPages CLI - Command-line interface for ebook ad removal."""

from __future__ import annotations

import sys
import logging
from pathlib import Path
from typing import Optional

import click

from cleanpages import __version__
from cleanpages.parser import ParserFactory, ParsedEbook
from cleanpages.detector import AdDetector, DetectionResult
from cleanpages.cleaner import EbookCleaner
from cleanpages.builder import EbookBuilder
from cleanpages.utils import (
    CleanPagesConfig,
    setup_logging,
    ensure_output_dir,
    get_output_path,
)

LOGGER = logging.getLogger(__name__)


@click.group()
@click.version_option(version=__version__)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="Enable verbose output",
)
@click.option(
    "-q",
    "--quiet",
    is_flag=True,
    help="Suppress all output except errors",
)
@click.pass_context
def cli(ctx, verbose: bool, quiet: bool) -> None:
    """CleanPages - Remove ads from ebook files.

    Supports ePub, MOBI, AZW3, and AZW4 formats.
    """
    setup_logging(verbose=verbose, quiet=quiet)
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet


@cli.command()
@click.argument(
    "input",
    type=click.Path(exists=True, path_type=Path),
)
@click.argument(
    "output",
    type=click.Path(path_type=Path),
    required=False,
)
@click.option(
    "-f",
    "--format",
    "output_format",
    type=click.Choice(["epub", "mobi", "azw3"], case_sensitive=False),
    default="epub",
    help="Output format (default: epub)",
)
@click.option(
    "-c",
    "--config",
    type=click.Path(exists=True, path_type=Path),
    help="Configuration file path",
)
@click.option(
    "--no-overwrite",
    is_flag=True,
    help="Don't overwrite existing files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Detect ads without removing them",
)
@click.option(
    "--show-report",
    is_flag=True,
    help="Show detailed detection report",
)
@click.pass_context
def clean(
    ctx,
    input: Path,
    output: Optional[Path],
    output_format: str,
    config: Optional[Path],
    no_overwrite: bool,
    dry_run: bool,
    show_report: bool,
) -> None:
    """Clean ads from an ebook file.

    INPUT: Path to the input ebook file (ePub, MOBI, AZW3, etc.)

    OUTPUT: Path to the output file (optional, defaults to INPUT_clean.ext)
    """
    try:
        cfg = _load_config(config)

        if output is None:
            output_dir = cfg.output_dir
            if output_dir:
                ensure_output_dir(output_dir)
            else:
                output_dir = input.parent

            ext = ".epub" if output_format else input.suffix
            output = get_output_path(
                input,
                output_dir,
                ext=ext,
                overwrite=not no_overwrite,
            )

        click.echo(f"Processing: {input}")

        parser = ParserFactory()
        click.echo("Parsing ebook...")
        ebook = parser.parse(input)
        click.echo(f"  Title: {ebook.title}")
        click.echo(f"  Author: {ebook.author}")
        click.echo(f"  Format: {ebook.format}")
        click.echo(f"  Chapters: {len(ebook.chapters)}")

        detector = AdDetector(cfg)
        click.echo("Detecting ads...")
        result = detector.detect(ebook)

        if show_report:
            click.echo("\n" + result.summary())

        ads_found = result.estimated_ads_removed
        if ads_found == 0:
            click.echo("No ads detected!")
            if not dry_run:
                click.echo(f"Copying original file to: {output}")
                output.write_bytes(input.read_bytes())
            return

        click.echo(f"Found {ads_found} potential ad elements")

        if dry_run:
            click.echo("\n[DRY RUN] Would remove:")
            click.echo(f"  - {len(result.get_high_confidence())} high confidence ads")
            click.echo(
                f"  - {len(result.get_medium_confidence())} medium confidence ads"
            )
            click.echo(f"  - {len(result.get_interstitial_pages())} interstitial pages")
            click.echo("\nNo changes were made.")
            return

        cleaner = EbookCleaner(cfg, detector)
        click.echo("Removing ads...")
        cleaned_ebook, clean_result = cleaner.clean(ebook)

        builder = EbookBuilder()
        click.echo(f"Building clean ebook: {output}")
        builder.build(cleaned_ebook, output, format=output_format)

        removed = clean_result.estimated_ads_removed
        click.echo(f"\n✓ Successfully cleaned ebook!")
        click.echo(f"  Removed {removed} ad elements")
        click.echo(f"  Output: {output}")

    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        if ctx.obj.get("verbose"):
            raise
        sys.exit(1)


@cli.command()
@click.argument(
    "input",
    type=click.Path(exists=True, path_type=Path),
)
@click.option(
    "-c",
    "--config",
    type=click.Path(exists=True, path_type=Path),
    help="Configuration file path",
)
@click.option(
    "--show-elements",
    is_flag=True,
    help="Show individual ad elements found",
)
@click.pass_context
def detect(
    ctx,
    input: Path,
    config: Optional[Path],
    show_elements: bool,
) -> None:
    """Detect ads in an ebook without removing them.

    INPUT: Path to the input ebook file
    """
    try:
        cfg = _load_config(config)

        click.echo(f"Scanning: {input}")

        parser = ParserFactory()
        ebook = parser.parse(input)

        detector = AdDetector(cfg)
        result = detector.detect(ebook)

        click.echo(f"\nTitle: {ebook.title}")
        click.echo(f"Author: {ebook.author}")
        click.echo(f"Chapters scanned: {len(ebook.chapters)}")
        click.echo(f"\nDetection Results:")
        click.echo(f"  High confidence: {len(result.get_high_confidence())}")
        click.echo(f"  Medium confidence: {len(result.get_medium_confidence())}")
        click.echo(f"  Interstitial pages: {len(result.get_interstitial_pages())}")
        click.echo(f"  Total elements checked: {result.total_elements_checked}")

        if show_elements:
            click.echo("\n--- Detected Ad Elements ---")
            for i, match in enumerate(result.matches, 1):
                confidence = "HIGH" if match.is_high_confidence else "MED"
                click.echo(f"  {i}. [{confidence}] {match.match_type}")
                click.echo(f"     Reason: {match.reason}")
                if match.chapter_id:
                    click.echo(f"     Chapter: {match.chapter_id}")

        if result.estimated_ads_removed > 0:
            click.echo(f"\n→ Run 'cleanpages clean {input}' to remove these ads")

    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        if ctx.obj.get("verbose"):
            raise
        sys.exit(1)


@cli.command()
@click.argument(
    "inputs",
    type=click.Path(exists=True, path_type=Path),
    nargs=-1,
)
@click.argument(
    "output_dir",
    type=click.Path(path_type=Path),
)
@click.option(
    "-c",
    "--config",
    type=click.Path(exists=True, path_type=Path),
    help="Configuration file path",
)
@click.option(
    "--pattern",
    "pattern",
    multiple=True,
    help="File patterns to match (e.g., '*.epub')",
)
@click.option(
    "--recursive",
    "-r",
    is_flag=True,
    help="Search directories recursively",
)
@click.pass_context
def batch(
    ctx,
    inputs: tuple[Path, ...],
    output_dir: Path,
    config: Optional[Path],
    pattern: tuple[str, ...],
    recursive: bool,
) -> None:
    """Clean multiple ebook files in batch.

    INPUTS: Files or directories to process

    OUTPUT_DIR: Directory for cleaned files
    """
    try:
        cfg = _load_config(config)
        ensure_output_dir(output_dir)

        files_to_process: list[Path] = []

        for input_path in inputs:
            if input_path.is_file():
                if _is_ebook(input_path):
                    files_to_process.append(input_path)
            elif input_path.is_dir():
                found = _find_ebooks_in_dir(input_path, pattern, recursive)
                files_to_process.extend(found)

        if not files_to_process:
            click.echo("No ebook files found to process.")
            return

        click.echo(f"Found {len(files_to_process)} files to process")

        parser = ParserFactory()
        detector = AdDetector(cfg)
        cleaner = EbookCleaner(cfg, detector)
        builder = EbookBuilder()

        success_count = 0
        error_count = 0

        with click.progressbar(
            files_to_process,
            label="Processing",
            show_pos=True,
        ) as bar:
            for input_path in bar:
                try:
                    ebook = parser.parse(input_path)
                    detector.detect(ebook)
                    cleaned_ebook, _ = cleaner.clean(ebook)

                    output_path = get_output_path(
                        input_path,
                        output_dir,
                        overwrite=False,
                    )
                    builder.build(cleaned_ebook, output_path)

                    success_count += 1

                except Exception as e:
                    LOGGER.error(f"Failed to process {input_path}: {e}")
                    error_count += 1

        click.echo(f"\n✓ Batch complete!")
        click.echo(f"  Processed: {success_count + error_count}")
        click.echo(f"  Success: {success_count}")
        if error_count > 0:
            click.echo(f"  Errors: {error_count}")

    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        if ctx.obj.get("verbose"):
            raise
        sys.exit(1)


@cli.command()
@click.argument(
    "config_file",
    type=click.Path(path_type=Path),
    default="~/.cleanpages.yaml",
)
@click.option(
    "--example",
    is_flag=True,
    help="Generate example configuration file",
)
def config(
    config_file: Path,
    example: bool,
) -> None:
    """Manage CleanPages configuration.

    CONFIG_FILE: Path to configuration file (default: ~/.cleanpages.yaml)
    """
    config_file = config_file.expanduser()

    if example or not config_file.exists():
        cfg = CleanPagesConfig.default()

        if config_file.exists():
            click.echo(f"Config file already exists: {config_file}")
            if not click.confirm("Overwrite?"):
                return

        cfg.to_file(config_file)
        click.echo(f"Created configuration file: {config_file}")
        click.echo("\nYou can edit this file to customize:")
        click.echo("  - Ad domain blocklist")
        click.echo("  - Pattern matching rules")
        click.echo("  - Detection sensitivity")
    else:
        click.echo(f"Configuration file: {config_file}")
        click.echo(f"Size: {config_file.stat().st_size} bytes")
        click.echo("\nTo view/edit: Open in a text editor")
        click.echo(f"\nTo reset: cleanpages config --example")


@cli.command()
@click.pass_context
def info(ctx) -> None:
    """Show CleanPages version and system information."""
    click.echo(f"CleanPages v{__version__}")
    click.echo(f"Python: {sys.version.split()[0]}")
    click.echo(f"Platform: {sys.platform}")


def _load_config(config_path: Optional[Path]) -> CleanPagesConfig:
    """Load configuration from file or use defaults."""
    if config_path:
        return CleanPagesConfig.from_file(config_path)

    default_config = Path("~/.cleanpages.yaml").expanduser()
    if default_config.exists():
        return CleanPagesConfig.from_file(default_config)

    return CleanPagesConfig.default()


def _is_ebook(path: Path) -> bool:
    """Check if a file is a supported ebook format."""
    supported = {".epub", ".mobi", ".azw", ".azw3", ".azw4"}
    return path.suffix.lower() in supported


def _find_ebooks_in_dir(
    directory: Path,
    patterns: tuple[str, ...],
    recursive: bool,
) -> list[Path]:
    """Find all ebook files in a directory."""
    if not patterns:
        patterns = ("*.epub", "*.mobi", "*.azw3", "*.azw4")

    found: list[Path] = []

    for pattern in patterns:
        if recursive:
            found.extend(directory.rglob(pattern))
        else:
            found.extend(directory.glob(pattern))

    return list(set(found))


def main() -> None:
    """Main entry point."""
    cli(obj={})


if __name__ == "__main__":
    main()
