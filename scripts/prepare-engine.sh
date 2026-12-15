#!/usr/bin/env bash
set -euo pipefail

ENGINE_GRADLE="engine/app_pojavlauncher/build.gradle"
test -f "$ENGINE_GRADLE" || {
  echo "Amethyst engine submodule is missing. Run git submodule update --init --recursive." >&2
  exit 1
}

python3 - "$ENGINE_GRADLE" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()

replacements = {
    'resValue "string", "app_name", "Amethyst (Debug)"':
        'resValue "string", "app_name", "Craft Launcher"',
    'resValue "string", "app_short_name", "Amethyst (Debug)"':
        'resValue "string", "app_short_name", "Craft Launcher"',
    'resValue "string", "app_name", "Amethyst"':
        'resValue "string", "app_name", "Craft Launcher"',
    'resValue "string", "app_short_name", "Amethyst"':
        'resValue "string", "app_short_name", "Craft Launcher"',
}

for old, new in replacements.items():
    if old in text:
        text = text.replace(old, new)

if text.count("compileSdk = 37") != 1:
    raise SystemExit("Unexpected upstream compileSdk; refusing to patch SDK level.")
text = text.replace(
    "compileSdk = 37",
    """compileSdk {
        version = release(36) {
            it.minorApiLevel = 1
        }
    }""",
    1
)

needle = "versionName getVersionName()"
if text.count(needle) != 1:
    raise SystemExit("Unexpected upstream Gradle layout; refusing to patch ABI settings.")
if "abiFilters 'arm64-v8a'" not in text:
    text = text.replace(needle, needle + "\n        ndk { abiFilters 'arm64-v8a' }", 1)

if 'resValue "string", "app_name", "Craft Launcher"' not in text:
    raise SystemExit("Could not apply Craft Launcher app label.")
path.write_text(text)
print("Prepared engine: Craft Launcher label + arm64-v8a ABI.")
PY

python3 scripts/integrate-craft-ui.py
