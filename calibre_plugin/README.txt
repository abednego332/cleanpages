"""CleanPages Calibre Plugin Bundle.

This directory contains the Calibre plugin bundle. To install:

1. Create a ZIP file of this directory (or the parent 'calibre_plugin' folder)
2. In Calibre, go to Preferences > Plugins
3. Click "Load plugin from file"
4. Select the ZIP file

For development:
    The plugin requires cleanpages to be installed in Calibre's Python environment.
    You can install it using:
        calibre-master/bin/calibre-debug -c "import subprocess; subprocess.run(['pip', 'install', '-e', '/path/to/cleanpages'])"
"""
