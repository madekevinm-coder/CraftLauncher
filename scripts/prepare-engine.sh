#!/usr/bin/env bash
set -euo pipefail

ENGINE_GRADLE="engine/app_pojavlauncher/build.gradle"
test -f "$ENGINE_GRADLE" || {
  echo "Minecraft engine source is missing. Run scripts/fetch-engine.sh first." >&2
  exit 1
}

python3 - "$ENGINE_GRADLE" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()

# Give CraftLauncher its own Android identity. Keep the upstream Java namespace
# intact because the engine source packages still use net.kdt.pojavlaunch.
replacements = {
    'applicationId "org.angelauramc.amethyst"':
        'applicationId "com.madekevinm.craftlauncher"',
    'resValue \'string\', \'application_package\', \'org.angelauramc.amethyst.debug\'':
        'resValue \'string\', \'application_package\', \'com.madekevinm.craftlauncher.debug\'',
    'resValue \'string\', \'application_package\', \'org.angelauramc.amethyst\'':
        'resValue \'string\', \'application_package\', \'com.madekevinm.craftlauncher\'',
    'resValue \'string\', \'storageProviderAuthorities\', \'org.angelauramc.amethyst.scoped.gamefolder.debug\'':
        'resValue \'string\', \'storageProviderAuthorities\', \'com.madekevinm.craftlauncher.scoped.gamefolder.debug\'',
    'resValue \'string\', \'shareProviderAuthority\', \'org.angelauramc.amethyst.scoped.controlfolder.debug\'':
        'resValue \'string\', \'shareProviderAuthority\', \'com.madekevinm.craftlauncher.scoped.controlfolder.debug\'',
    'resValue \'string\', \'storageProviderAuthorities\', \'org.angelauramc.amethyst.scoped.gamefolder\'':
        'resValue \'string\', \'storageProviderAuthorities\', \'com.madekevinm.craftlauncher.scoped.gamefolder\'',
    'resValue "string", "app_name", "Amethyst (Debug)"':
        'resValue "string", "app_name", "CraftLauncher"',
    'resValue "string", "app_short_name", "Amethyst (Debug)"':
        'resValue "string", "app_short_name", "CraftLauncher"',
    'resValue "string", "app_name", "Amethyst"':
        'resValue "string", "app_name", "CraftLauncher"',
    'resValue "string", "app_short_name", "Amethyst"':
        'resValue "string", "app_short_name", "CraftLauncher"',
}

for old, new in replacements.items():
    if old in text:
        text = text.replace(old, new)

required = [
    'applicationId "com.madekevinm.craftlauncher"',
    'resValue \'string\', \'application_package\', \'com.madekevinm.craftlauncher.debug\'',
    'resValue \'string\', \'application_package\', \'com.madekevinm.craftlauncher\'',
    'resValue "string", "app_name", "CraftLauncher"',
    'resValue "string", "app_short_name", "CraftLauncher"',
    'resValue \'string\', \'storageProviderAuthorities\', \'com.madekevinm.craftlauncher.scoped.gamefolder.debug\'',
    'resValue \'string\', \'shareProviderAuthority\', \'com.madekevinm.craftlauncher.scoped.controlfolder.debug\'',
    'resValue \'string\', \'storageProviderAuthorities\', \'com.madekevinm.craftlauncher.scoped.gamefolder\'',
]
for value in required:
    if value not in text:
        raise SystemExit(f"CraftLauncher identity patch failed; missing: {value}")

if "org.angelauramc.amethyst" in text:
    raise SystemExit("Amethyst Android application identity remains in build.gradle.")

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

path.write_text(text)
print("Prepared CraftLauncher: unique application ID, app label, storage provider authority, and ARM64 ABI.")
PY
