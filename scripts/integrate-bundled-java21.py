#!/usr/bin/env python3
from pathlib import Path

path = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/NewJREUtil.java")
text = path.read_text()
needle = '        String arch = archAsString(getDeviceArchitecture());\n'
if text.count(needle) != 1:
    raise SystemExit("Could not identify the Java runtime architecture block safely.")

insert = needle + '''
        // Prefer the checksum-verified Java 21 ARM64 archive bundled in this APK.
        // This avoids the unreliable first-run GitHub release download on Android.
        if (javaVersion == 21 && "arm64".equals(arch)) {
            try (java.io.InputStream bundledRuntime =
                         activity.getAssets().open("components/jre-21/jre21-android-arm64.tar.xz")) {
                String bundledName = "External-21";
                MultiRTUtils.installRuntimeNamed(NATIVE_LIB_DIR, bundledRuntime, bundledName);
                MultiRTUtils.postPrepare(bundledName);
                Runtime bundled = MultiRTUtils.forceReread(bundledName);
                if (bundled.versionString == null || bundled.javaVersion != 21
                        || Architecture.archAsInt(bundled.arch) != getDeviceArchitecture()) {
                    MultiRTUtils.removeRuntimeNamed(bundledName);
                    throw new IOException("Bundled Java 21 failed runtime validation.");
                }
                return;
            } catch (java.io.FileNotFoundException missingBundledRuntime) {
                Log.w("NewJREUtil", "Bundled Java 21 asset is absent; using verified network downloader.",
                        missingBundledRuntime);
            }
        }
'''
text = text.replace(needle, insert, 1)
path.write_text(text)
print("Configured Java 21 ARM64 to install from the verified APK asset first.")
