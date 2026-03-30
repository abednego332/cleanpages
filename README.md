# CleanPages

Cross-platform ebook ad blocker for removing advertisements from ePub, MOBI, and AZW3 files.

## Features

- **Multi-format Support**: Works with ePub, MOBI, AZW3, and AZW4 formats
- **Heuristic Detection**: Uses pattern matching to identify common ad elements
- **Batch Processing**: Clean multiple files at once
- **Calibre Integration**: Plugin available for Calibre users
- **Configurable**: Customize detection patterns via YAML configuration
- **Dry Run Mode**: Preview ads before removal

## Installation

### From Source

```bash
pip install -e .
```

### With Optional Dependencies

```bash
pip install -e ".[all]"  # Install all optional dependencies
pip install -e ".[epub]"  # ePub support only
pip install -e ".[mobi]"  # MOBI support only
```

## Usage

### CLI

```bash
# Clean a single file
cleanpages clean input.epub

# Clean and specify output
cleanpages clean input.epub output.epub

# Dry run - see what would be removed
cleanpages clean input.epub --dry-run

# Detailed detection report
cleanpages detect input.epub --show-elements

# Batch process a directory
cleanpages batch ./books/ ./clean_books/

# Generate configuration file
cleanpages config --example
```

### Python API

```python
from cleanpages.parser import ParserFactory
from cleanpages.detector import AdDetector
from cleanpages.cleaner import EbookCleaner
from cleanpages.builder import EbookBuilder

# Parse ebook
parser = ParserFactory()
ebook = parser.parse("input.epub")

# Detect ads
detector = AdDetector()
result = detector.detect(ebook)
print(f"Found {result.estimated_ads_removed} ads")

# Clean and save
cleaner = EbookCleaner()
cleaned_ebook, _ = cleaner.clean(ebook)

builder = EbookBuilder()
builder.build(cleaned_ebook, "output.epub")
```

## Configuration

CleanPages uses a YAML configuration file (`~/.cleanpages.yaml` by default). Generate a default config:

```bash
cleanpages config --example
```

### Example Configuration

```yaml
ad_domains:
  - doubleclick.net
  - googlesyndication.com
  - amazon-adsystem.com

ad_patterns:
  - advertisement
  - sponsored
  - promo

ad_classes:
  - ad
  - advertisement
  - sponsor
  - promo

ad_ids:
  - google_ads
  - amazon-ads

remove_interstitial_pages: true
remove_sponsored_content: true
min_ad_image_width: 300
min_ad_image_height: 50
```

## Calibre Plugin

1. Package the `calibre_plugin` directory as a ZIP file
2. In Calibre, go to **Preferences > Plugins**
3. Click **Load plugin from file**
4. Select the ZIP file

The plugin will automatically clean ads when importing books into your Calibre library.

## Supported Ad Types

- Interstitial ad pages
- Banner advertisements
- Sponsored content notices
- Ad links to known ad domains
- Full-width promotional images
- Class/ID-based ad elements

## Requirements

- Python 3.9+
- beautifulsoup4
- lxml
- click
- pyyaml

## License

MIT License

## Contributing

Contributions welcome! Please read the contribution guidelines first.
