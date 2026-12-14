# Integration audit

Source audited: uploaded `CraftLauncher_DOWNLOAD.zip` (167 MiB compressed).

## Confirmed
- Android project module: `app_pojavlauncher`.
- Gradle wrapper 9.6.1, Android Gradle Plugin 9.3.1.
- JDK 21 requirement and Android NDK 27.3.13750724.
- ARM64 ABI filtering is configured.
- Craft UI opens the native Amethyst launcher activity.

## Missing / not verified
- `androidnsbypass/` is empty although Gradle includes it as a project dependency.
- SDL, sdl2-compat, and MobileGlues Git submodule contents are absent.
- No GL4ES shared library was found in the archive; renderer availability is not verified.
- Java 21 ARM64 runtime is not bundled.
- Full APK build and on-device Minecraft launch are not verified.

## Required before APK release
Restore the missing native submodules, complete a JDK 21 / SDK 37 / NDK 27.3.13750724 ARM64 build, then verify Minecraft startup on an Android device. Do not label the renderer functional or publish an APK as install-ready before those checks pass.
