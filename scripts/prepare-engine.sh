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

# Keep upstream pluginManagement repositories and marker resolution unchanged.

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

# Harden the upstream Java runtime downloader and fix tar symlink extraction.
python3 - <<'PY'
from pathlib import Path
import re

multi = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/multirt/MultiRTUtils.java")
data = multi.read_text()
old_link = "Os.symlink(tarEntry.getName(), tarEntry.getLinkName());"
new_link = "Os.symlink(tarEntry.getLinkName(), destPath.getAbsolutePath());"
if old_link in data:
    data = data.replace(old_link, new_link, 1)
elif new_link not in data:
    raise SystemExit("Unexpected MultiRTUtils symlink extraction code; refusing unsafe patch.")
multi.write_text(data)

download = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/utils/DownloadUtils.java")
data = download.read_text()
pattern = re.compile(
    r"        HttpURLConnection conn = \(HttpURLConnection\) new URL\(urlInput\)\.openConnection\(\);\n"
    r".*?"
    r"            conn\.disconnect\(\);\n"
    r"        \} catch \(IOException e\) \{\n"
    r"            throw new IOException\(\"Unable to download from \" \+ urlInput, e\);\n"
    r"        \}",
    re.S
)
replacement = """        HttpURLConnection conn = (HttpURLConnection) new URL(urlInput).openConnection();
        conn.setInstanceFollowRedirects(true);
        conn.setRequestProperty("User-Agent", USER_AGENT);
        conn.setRequestProperty("Accept", "application/octet-stream");
        conn.setConnectTimeout(TIME_OUT);
        conn.setReadTimeout(30000);
        try {
            int responseCode = conn.getResponseCode();
            if (responseCode != HttpURLConnection.HTTP_OK) {
                throw new IOException("Server returned HTTP " + responseCode + ": " + conn.getResponseMessage());
            }
            int length = Math.max(conn.getContentLength(), 0);
            if (buffer == null) buffer = new byte[65535];
            int current;
            int overall = 0;
            try (InputStream readStr = conn.getInputStream();
                 FileOutputStream fos = new FileOutputStream(outputFile)) {
                while ((current = readStr.read(buffer)) != -1) {
                    overall += current;
                    fos.write(buffer, 0, current);
                    monitor.updateProgress(overall, length);
                }
                fos.getFD().sync();
            }
        } catch (IOException e) {
            throw new IOException("Unable to download from " + urlInput, e);
        } finally {
            conn.disconnect();
        }"""
data2, count = pattern.subn(lambda _: replacement, data, count=1)
if count != 1:
    if "conn.setRequestProperty(\"Accept\", \"application/octet-stream\")" not in data:
        raise SystemExit("Unexpected DownloadUtils implementation; refusing downloader patch.")
else:
    download.write_text(data2)

jre = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/NewJREUtil.java")
data = jre.read_text()
old_block = """            File outputFile = new File(Tools.DIR_CACHE, String.format("jre%s-android-%s.tar.xz", javaVersion, arch));
            DownloaderProgressWrapper monitor = new DownloaderProgressWrapper(R.string.newdl_downloading_jre_runtime,
                    ProgressLayout.UNPACK_RUNTIME);
            monitor.extraString = Integer.toString(javaVersion);
            DownloadUtils.downloadFileMonitored(
                    getJreSource(javaVersion, arch),
                    outputFile,
                    null,
                    monitor
            );
            String jreName = "External-" + javaVersion;
            MultiRTUtils.installRuntimeNamed(NATIVE_LIB_DIR, new FileInputStream(outputFile), jreName);
            MultiRTUtils.postPrepare(jreName);
            outputFile.delete();
        } catch (IOException e) {
            throw new RuntimeException("Failed to download Java "+javaVersion+" for "+arch, e);
        }"""
new_block = """            File outputFile = new File(Tools.DIR_CACHE, String.format("jre%s-android-%s.tar.xz", javaVersion, arch));
            if (outputFile.exists() && !outputFile.delete()) {
                throw new IOException("Cannot clear an incomplete Java download: " + outputFile.getAbsolutePath());
            }
            DownloaderProgressWrapper monitor = new DownloaderProgressWrapper(R.string.newdl_downloading_jre_runtime,
                    ProgressLayout.UNPACK_RUNTIME);
            monitor.extraString = Integer.toString(javaVersion);
            DownloadUtils.downloadFileMonitored(
                    getJreSource(javaVersion, arch),
                    outputFile,
                    null,
                    monitor
            );
            // Reject error pages, empty responses, and truncated files before attempting extraction.
            byte[] xzMagic = new byte[] {(byte)0xFD, 0x37, 0x7A, 0x58, 0x5A, 0x00};
            try (FileInputStream check = new FileInputStream(outputFile)) {
                byte[] header = new byte[xzMagic.length];
                int read = check.read(header);
                if (read != xzMagic.length || !java.util.Arrays.equals(header, xzMagic)) {
                    throw new IOException("The Java download is not a valid XZ runtime archive.");
                }
            }
            String jreName = "External-" + javaVersion;
            MultiRTUtils.installRuntimeNamed(NATIVE_LIB_DIR, new FileInputStream(outputFile), jreName);
            MultiRTUtils.postPrepare(jreName);
            Runtime installed = MultiRTUtils.forceReread(jreName);
            if (installed.versionString == null || installed.javaVersion != javaVersion
                    || Architecture.archAsInt(installed.arch) != getDeviceArchitecture()) {
                throw new IOException("The downloaded Java runtime failed version or ARM architecture validation.");
            }
            if (!outputFile.delete()) Log.w("NewJREUtil", "Could not delete cached Java archive: " + outputFile);
        } catch (IOException e) {
            File failedArchive = new File(Tools.DIR_CACHE, String.format("jre%s-android-%s.tar.xz", javaVersion, archAsString(getDeviceArchitecture())));
            if (failedArchive.exists()) failedArchive.delete();
            throw new RuntimeException("Failed to download or install Java "+javaVersion+" for "+arch, e);
        }"""
if old_block in data:
    data = data.replace(old_block, new_block, 1)
elif "The Java download is not a valid XZ runtime archive." not in data:
    raise SystemExit("Unexpected NewJREUtil download block; refusing runtime patch.")
jre.write_text(data)
print("Patched Java runtime HTTP handling, partial-download cleanup, XZ validation, runtime registration checks, and tar symlink extraction.")
PY

python3 scripts/integrate-craft-ui.py
