#!/bin/bash
# Build "Demented Toolbox.app" and a .dmg with PyInstaller. Run from v2/. Stamps the build number from $BUILD (default 0).
set -euo pipefail
BUILD="${BUILD:-0}"
printf 'BUILD = %s\n' "$BUILD" > tbx/build_info.py
if [ -n "${NO_WEBVIEW:-}" ]; then
  python3 -m pip install --quiet --disable-pip-version-check pyinstaller            # browser-based app (no native window; works on older Python)
else
  python3 -m pip install --quiet --disable-pip-version-check pyinstaller pywebview  # embedded native window (needs Python 3.11+)
fi
rm -rf build dist
python3 -m PyInstaller --noconfirm --windowed --name "Demented Toolbox" \
  --osx-bundle-identifier com.dementedtoolbox.app \
  --paths . --collect-submodules tbx \
  --add-data "web:web" \
  main.py
test -d "dist/Demented Toolbox.app"
codesign --force --deep --sign - "dist/Demented Toolbox.app" || true
echo "built dist/Demented Toolbox.app (build $BUILD)"
# dmg
rm -rf dmg DementedToolbox.dmg; mkdir dmg
cp -R "dist/Demented Toolbox.app" dmg/ && ln -s /Applications dmg/Applications
for i in 1 2 3 4 5; do hdiutil create -volname "Demented Toolbox" -srcfolder dmg -ov -format UDZO DementedToolbox.dmg && break; sleep 8; done
echo "built DementedToolbox.dmg"
