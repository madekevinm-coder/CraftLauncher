#!/usr/bin/env bash
set -euo pipefail

ENGINE_GRADLE="engine/app_pojavlauncher/build.gradle"
test -f "$ENGINE_GRADLE" || {
  echo "Amethyst engine submodule is missing. Run git submodule update --init --recursive." >&2
  exit 1
}

# The pinned upstream snapshot requests AGP 9.3.1 in both the root and
# app module build files. Keep every Android plugin declaration on 9.3.1.
python3 - <<'PY'
from pathlib import Path
import re

pattern = re.compile(
    r"""(id\s+['"]com\.android\.(?:application|library)['"]\s+version\s+['"])[^'"]+(['"])"""
)
patched = 0
for path in Path("engine").rglob("*"):
    if path.is_file() and path.suffix in (".gradle", ".kts"):
        original = path.read_text(errors="replace")
        updated, count = pattern.subn(r"\g<1>9.3.1\g<2>", original)
        if count:
            path.write_text(updated)
            patched += count

if patched < 2:
    raise SystemExit(f"Expected at least 2 Android Gradle plugin declarations; patched {patched}.")
for path in Path("engine").rglob("*"):
    if path.is_file() and path.suffix in (".gradle", ".kts"):
        data = path.read_text(errors="replace")
        matches = re.findall(
            r"""id\s+['"]com\.android\.(?:application|library)['"]\s+version\s+['"]([^'"]+)['"]""",
            data
        )
        if any(version != "9.3.1" for version in matches):
            raise SystemExit(f"Unexpected Android Gradle Plugin version remains in {path}: {matches}")
print(f"Verified {patched} Android Gradle Plugin declaration(s) at version 9.3.1.")
PY

# Google Maven publishes the AGP implementation artifact, but plugin-marker
# resolution can fail in this upstream build. Map Android plugin IDs directly
# to the published implementation module.
python3 - <<'PY'
from pathlib import Path

path = Path("engine/settings.gradle")
text = path.read_text()
needle = "pluginManagement {"
block = """pluginManagement {
    resolutionStrategy {
        eachPlugin {
            if (requested.id.id == "com.android.application" ||
                requested.id.id == "com.android.library") {
                useModule("com.android.tools.build:gradle:" + requested.version)
            }
        }
    }
"""
if text.count(needle) != 1:
    raise SystemExit("Unexpected engine/settings.gradle pluginManagement layout.")
text = text.replace(needle, block, 1)
if "useModule(\"com.android.tools.build:gradle:\" + requested.version)" not in text:
    raise SystemExit("AGP implementation mapping verification failed.")
path.write_text(text)
print("Configured direct AGP implementation resolution through Google Maven.")
PY

python3 - "$ENGINE_GRADLE" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()

# Keep the upstream Java namespace intact, but give the installed application
# its own CraftLauncher package identity and authorities.
text = text.replace(
    'applicationId "org.angelauramc.amethyst"',
    'applicationId "com.madekevinm.craftlauncher"'
)
replacements = {
    'resValue "string", "app_name", "Amethyst (Debug)"':
        'resValue "string", "app_name", "Craft Launcher"',
    'resValue "string", "app_short_name", "Amethyst (Debug)"':
        'resValue "string", "app_short_name", "Craft Launcher"',
    'resValue "string", "app_name", "Amethyst"':
        'resValue "string", "app_name", "Craft Launcher"',
    'resValue "string", "app_short_name", "Amethyst"':
        'resValue "string", "app_short_name", "Craft Launcher"',
    "'org.angelauramc.amethyst.debug'":
        "'com.madekevinm.craftlauncher.debug'",
    "'org.angelauramc.amethyst'":
        "'com.madekevinm.craftlauncher'",
    "'org.angelauramc.amethyst.scoped.gamefolder.debug'":
        "'com.madekevinm.craftlauncher.scoped.gamefolder.debug'",
    "'org.angelauramc.amethyst.scoped.controlfolder.debug'":
        "'com.madekevinm.craftlauncher.scoped.controlfolder.debug'",
    "'org.angelauramc.amethyst.scoped.gamefolder'":
        "'com.madekevinm.craftlauncher.scoped.gamefolder'",
}
for old, new in replacements.items():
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

required = [
    'applicationId "com.madekevinm.craftlauncher"',
    'resValue "string", "app_name", "Craft Launcher"',
    "'com.madekevinm.craftlauncher.debug'",
    "'com.madekevinm.craftlauncher.scoped.gamefolder.debug'",
]
if any(x not in text for x in required):
    raise SystemExit("CraftLauncher package/label/provider patch incomplete.")
path.write_text(text)
print("Prepared CraftLauncher package identity, label, authorities and arm64-v8a ABI.")
PY

# Replace Amethyst adaptive/legacy launcher artwork with the approved CraftLauncher logo.
python3 - "engine/app_pojavlauncher" "ui/craft_launcher_logo.png" <<'PY'
from pathlib import Path
from PIL import Image, ImageOps
import sys

app = Path(sys.argv[1])
logo_path = Path(sys.argv[2])
logo = Image.open(logo_path).convert("RGBA")
if logo.width < 64 or logo.height < 64:
    raise SystemExit("CraftLauncher logo source is unexpectedly small.")

# Android adaptive icons use a transparent 432px foreground canvas.
canvas = Image.new("RGBA", (432, 432), (0, 0, 0, 0))
fit = ImageOps.contain(logo, (300, 300), method=Image.Resampling.LANCZOS)
canvas.alpha_composite(fit, ((432-fit.width)//2, (432-fit.height)//2))
background = Image.new("RGBA", (432, 432), (246, 248, 245, 255))

for folder in (app / "src/main/res").glob("mipmap-*"):
    if not folder.is_dir():
        continue
    for name in ("ic_launcher.webp", "ic_launcher_round.webp"):
        target = folder / name
        if target.exists():
            size = Image.open(target).size
            ImageOps.fit(logo, size, method=Image.Resampling.LANCZOS).save(target, "WEBP", quality=96, method=6)
    fg = folder / "ic_launcher_foreground.webp"
    bg = folder / "ic_launcher_background.webp"
    if fg.exists():
        size = Image.open(fg).size
        ImageOps.fit(canvas, size, method=Image.Resampling.LANCZOS).save(fg, "WEBP", quality=96, method=6)
    if bg.exists():
        size = Image.open(bg).size
        ImageOps.fit(background, size, method=Image.Resampling.LANCZOS).save(bg, "WEBP", quality=96, method=6)

# Patch visible upstream crash text that would expose Amethyst branding.
strings = app / "src/main/res/values/strings.xml"
if strings.exists():
    data = strings.read_text()
    data = data.replace("Amethyst has unexpectedly crashed", "Craft Launcher mengalami gangguan")
    data = data.replace('<string name="app_name" translatable="false">Amethyst</string>',
                        '<string name="app_name" translatable="false">Craft Launcher</string>')
    data = data.replace('<string name="error_fatal">Amethyst has unexpectedly crashed</string>',
                        '<string name="error_fatal">Craft Launcher mengalami gangguan</string>')
    strings.write_text(data)
print("CraftLauncher adaptive and legacy launcher icons replaced.")
PY

# Give Minecraft data its own CraftLauncher directory instead of the upstream Amethyst path.
python3 - <<'PY'
from pathlib import Path
path = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/Tools.java")
text = path.read_text()
old = 'new File(Environment.getExternalStorageDirectory(),"games/Amethyst")'
new = 'new File(Environment.getExternalStorageDirectory(),"games/CraftLauncher")'
if old not in text:
    raise SystemExit("Expected upstream fallback game directory was not found.")
text = text.replace(old, new, 1)
old_default = '"/games/Amethyst"'
if old_default in text:
    text = text.replace(old_default, '"/games/CraftLauncher"', 1)
path.write_text(text)
print("Minecraft game data directory renamed to /games/CraftLauncher.")
PY

python3 scripts/integrate-craft-ui.py
