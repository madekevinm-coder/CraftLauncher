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

# Ensure plugin transitive dependencies can resolve from Maven Central as well as Google/Plugin Portal.
python3 - <<'PY'
from pathlib import Path
path = Path("engine/settings.gradle")
text = path.read_text()
block = """pluginManagement {
    repositories {
        gradlePluginPortal()
        google()
    }
}"""
patched = """pluginManagement {
    repositories {
        gradlePluginPortal()
        google()
        mavenCentral()
    }
}"""
if block in text:
    text = text.replace(block, patched, 1)
elif "pluginManagement" in text and "mavenCentral()" not in text.split("dependencyResolutionManagement", 1)[0]:
    raise SystemExit("Unexpected Gradle pluginManagement repository layout.")
path.write_text(text)
print("Added Maven Central to Gradle plugin repositories.")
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

# Harden runtime downloads, verify the official ARM64 JRE21 release, and fix tar links.
python3 - <<'PY'
from pathlib import Path
import re

base = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch")

multi = base / "multirt/MultiRTUtils.java"
data = multi.read_text()
old_link = "Os.symlink(tarEntry.getName(), tarEntry.getLinkName());"
new_link = "Os.symlink(tarEntry.getLinkName(), destPath.getAbsolutePath());"
if old_link in data:
    data = data.replace(old_link, new_link, 1)
elif new_link not in data:
    raise SystemExit("Unexpected MultiRTUtils symbolic-link code.")
old_cache = """        ProgressLayout.clearProgress(ProgressLayout.UNPACK_RUNTIME);
        read(name);"""
new_cache = """        ProgressLayout.clearProgress(ProgressLayout.UNPACK_RUNTIME);
        sCache.remove(name);
        read(name);"""
if old_cache in data:
    data = data.replace(old_cache, new_cache, 1)
elif new_cache not in data:
    raise SystemExit("Unexpected MultiRTUtils runtime-cache code.")
multi.write_text(data)

download = base / "utils/DownloadUtils.java"
data = download.read_text()
start_download = data.index("    public static void downloadFileMonitored(")
end_download = data.index("    public static <T> T downloadStringCached", start_download)
replacement = """    public static void downloadFileMonitored(String urlInput, File outputFile, @Nullable byte[] buffer,
                                             Tools.DownloaderFeedback monitor) throws IOException {
        FileUtils.ensureParentDirectory(outputFile);
        HttpURLConnection conn = (HttpURLConnection) new URL(urlInput).openConnection();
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
                fos.flush();
                fos.getFD().sync();
            }
            if (length > 0 && outputFile.length() != length) {
                throw new EOFException("Incomplete download: expected " + length + " bytes, received " + outputFile.length());
            }
        } catch (IOException e) {
            throw new IOException("Unable to download from " + urlInput, e);
        } finally {
            conn.disconnect();
        }
    }

"""
data = data[:start_download] + replacement + data[end_download:]
old_ensure = """    public static <T> T ensureSha1(File outputFile, @Nullable String sha1, Callable<T> downloadFunction) throws IOException {
        // Skip if needed
        if(sha1 == null) {
            // If the file exists and we don't know it's SHA1, don't try to redownload it.
            if(outputFile.exists()) return null;
            else return downloadFile(downloadFunction);
        }

        int attempts = 0;
        boolean fileOkay = verifyFile(outputFile, sha1);
        T result = null;
        while (attempts < 5 && !fileOkay){
            attempts++;
            downloadFile(downloadFunction);
            fileOkay = verifyFile(outputFile, sha1);
        }
        if(!fileOkay) throw new SHA1VerificationException("SHA1 verifcation failed after 5 download attempts");
        return result;
    }"""
new_ensure = """    public static <T> T ensureSha1(File outputFile, @Nullable String sha1, Callable<T> downloadFunction) throws IOException {
        if (sha1 == null) {
            if (outputFile.exists()) return null;
            return downloadFile(downloadFunction);
        }

        IOException lastError = null;
        for (int attempt = 1; attempt <= 5; attempt++) {
            if (verifyFile(outputFile, sha1)) return null;

            // Never let a truncated response be reused as a completed Minecraft asset.
            if (outputFile.exists() && !outputFile.delete()) {
                throw new IOException("Cannot remove incomplete download: " + outputFile.getAbsolutePath());
            }

            try {
                T result = downloadFile(downloadFunction);
                if (verifyFile(outputFile, sha1)) return result;
                lastError = new SHA1VerificationException(
                        "SHA-1 verification failed on attempt " + attempt + " of 5");
            } catch (IOException error) {
                lastError = error;
            }

            if (outputFile.exists() && !outputFile.delete()) {
                throw new IOException("Cannot remove failed download: " + outputFile.getAbsolutePath(), lastError);
            }

            if (attempt < 5) {
                try {
                    Thread.sleep(700L * attempt);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    throw new IOException("Minecraft download retry was interrupted.", interrupted);
                }
            }
        }

        throw new IOException("Download failed after 5 attempts; last error: "
                + (lastError == null ? "unknown error" : lastError.getMessage()), lastError);
    }"""
if old_ensure not in data:
    raise SystemExit("Unexpected upstream ensureSha1 implementation; refusing unsafe patch.")
data = data.replace(old_ensure, new_ensure, 1)
download.write_text(data)

progress = base / "progresskeeper/DownloaderProgressWrapper.java"
data = progress.read_text()
old = """        ProgressKeeper.submitProgress(mProgressRecord, (int) Math.max((float)curr/max*100,0), mProgressString, va);"""
new = """        int percent = max > 0 ? (int) Math.min(100L, Math.max(0L, (long) curr * 100L / max)) : 0;
        ProgressKeeper.submitProgress(mProgressRecord, percent, mProgressString, va);"""
if old in data:
    data = data.replace(old, new, 1)
elif new not in data:
    raise SystemExit("Unexpected downloader progress calculation.")
progress.write_text(data)

jre = base / "NewJREUtil.java"
data = jre.read_text()
if "import java.security.MessageDigest;" not in data:
    data = data.replace("import java.io.IOException;", "import java.io.IOException;\nimport java.security.MessageDigest;\nimport java.security.NoSuchAlgorithmException;")
start = data.index("    private static void tryDownloadRuntime(Context activity, int javaVersion){")
end = data.index("\n    private enum InternalRuntime", start)
new_method = r'''    private static String expectedRuntimeSha256(int javaVersion, String arch) {
        if (!"arm64".equals(arch)) return null;
        if (javaVersion == 17) return "e162c860fe05ee4a4e4af7606437419879f6c748386a7b09fa77d10db6a64091";
        if (javaVersion == 21) return "8d41ec401ee59f7722df60ed991f81ad146e130452804bfdd8a05d3436f7bbfe";
        if (javaVersion == 25) return "d3eb7afe2240c26728a1bb440502c5f18ac3883e932d202dd7f0c9bcbbce4c37";
        return null;
    }

    private static String calculateSha256(File file) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (FileInputStream input = new FileInputStream(file)) {
                byte[] buffer = new byte[65536];
                int count;
                while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
            }
            StringBuilder result = new StringBuilder(64);
            for (byte value : digest.digest()) result.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
            return result.toString();
        } catch (NoSuchAlgorithmException error) {
            throw new IOException("SHA-256 is unavailable on this Android runtime.", error);
        }
    }

    private static void tryDownloadRuntime(Context activity, int javaVersion){
        if (!isOnline(activity)) throw new RuntimeException(activity.getString(R.string.multirt_no_internet));
        String arch = archAsString(getDeviceArchitecture());
        if (!isJavaVersionAvailableForDownload(javaVersion)) throw new RuntimeException("Java " + javaVersion + " is not available for download.");
        if ((getDeviceArchitecture() == Architecture.ARCH_X86 && javaVersion >= 21)
                || getDeviceArchitecture() == Architecture.ARCH_X86_64 && javaVersion >= 25) {
            throw new RuntimeException("Java " + javaVersion + " is not supported on this CPU architecture.");
        }

        String fileName = String.format(java.util.Locale.ROOT, "jre%s-android-%s.tar.xz", javaVersion, arch);
        File outputFile = new File(Tools.DIR_CACHE, fileName);
        File partialFile = new File(Tools.DIR_CACHE, fileName + ".part");
        String runtimeName = "External-" + javaVersion;

        try {
            if (partialFile.exists() && !partialFile.delete()) throw new IOException("Cannot remove incomplete Java download.");
            if (outputFile.exists() && !outputFile.delete()) throw new IOException("Cannot replace cached Java archive.");

            DownloaderProgressWrapper monitor = new DownloaderProgressWrapper(
                    R.string.newdl_downloading_jre_runtime, ProgressLayout.UNPACK_RUNTIME);
            monitor.extraString = Integer.toString(javaVersion);
            DownloadUtils.downloadFileMonitored(getJreSource(javaVersion, arch), partialFile, null, monitor);

            byte[] xzMagic = new byte[] {(byte)0xFD, 0x37, 0x7A, 0x58, 0x5A, 0x00};
            if (!partialFile.isFile() || partialFile.length() < 1024 * 1024) {
                throw new IOException("The Java runtime archive is empty or unexpectedly small.");
            }
            try (FileInputStream check = new FileInputStream(partialFile)) {
                byte[] header = new byte[xzMagic.length];
                int read = check.read(header);
                if (read != xzMagic.length || !java.util.Arrays.equals(header, xzMagic)) {
                    throw new IOException("The server response is not a valid XZ Java runtime archive.");
                }
            }

            String expectedSha256 = expectedRuntimeSha256(javaVersion, arch);
            if (expectedSha256 != null && !expectedSha256.equals(calculateSha256(partialFile))) {
                throw new IOException("Java runtime SHA-256 verification failed.");
            }

            if (!partialFile.renameTo(outputFile)) throw new IOException("Cannot finalize the Java runtime download.");

            try (FileInputStream runtimeStream = new FileInputStream(outputFile)) {
                MultiRTUtils.installRuntimeNamed(NATIVE_LIB_DIR, runtimeStream, runtimeName);
            }
            MultiRTUtils.forceReread(runtimeName);
            MultiRTUtils.postPrepare(runtimeName);
            Runtime installed = MultiRTUtils.forceReread(runtimeName);
            if (installed.versionString == null || installed.javaVersion != javaVersion
                    || Architecture.archAsInt(installed.arch) != getDeviceArchitecture()) {
                MultiRTUtils.removeRuntimeNamed(runtimeName);
                throw new IOException("Installed Java runtime failed Java-version or CPU-architecture validation.");
            }

            if (!outputFile.delete()) Log.w("NewJREUtil", "Could not delete cached Java archive: " + outputFile);
        } catch (IOException error) {
            if (partialFile.exists()) partialFile.delete();
            if (outputFile.exists()) outputFile.delete();
            throw new RuntimeException("Failed to download or install Java " + javaVersion + " for " + arch + ": "
                    + error.getMessage(), error);
        }
    }

    /** Downloads, installs and verifies a runtime. Safe to call from a worker thread. */
    public static Runtime downloadExternalRuntime(Context context, int javaVersion) {
        String runtimeName = "External-" + javaVersion;
        Runtime installed = MultiRTUtils.forceReread(runtimeName);
        if (installed.versionString != null && installed.javaVersion == javaVersion
                && Architecture.archAsInt(installed.arch) == getDeviceArchitecture()) return installed;
        tryDownloadRuntime(context, javaVersion);
        installed = MultiRTUtils.forceReread(runtimeName);
        if (installed.versionString == null || installed.javaVersion != javaVersion
                || Architecture.archAsInt(installed.arch) != getDeviceArchitecture()) {
            throw new RuntimeException("Java " + javaVersion + " was downloaded but did not pass installation verification.");
        }
        return installed;
    }
'''
data = data[:start] + new_method + data[end:]
jre.write_text(data)
print("Applied verified Java runtime download, installation, and progress fixes.")
PY

python3 scripts/integrate-craft-ui.py
