# Craft Launcher

Android launcher project based on the Amethyst/PojavLauncher engine, with the Craft Launcher WebView home screen.

## Verified source-package facts

The uploaded `CraftLauncher_DOWNLOAD.zip` contains an Android native project:
- Android application module: `app_pojavlauncher`
- Gradle wrapper: 9.6.1
- Android Gradle Plugin: 9.3.1
- Required JDK: 21
- Android NDK: 27.3.13750724
- ARM64 ABI filtering is configured.
- Craft home page is packaged at `app_pojavlauncher/src/main/assets/index.html`.
- The Craft home screen opens the native Amethyst launcher activity.

## Build blockers

The uploaded archive is incomplete for a standalone build. The Git submodule contents for `androidnsbypass`, `SDL`, `sdl2-compat`, and `MobileGlues` are missing. The `androidnsbypass/` directory is empty even though Gradle includes it as a project dependency.

No GL4ES shared library was found in the archive, and MobileGlues source is absent. A working renderer therefore cannot be claimed.

The archive also marks a complete Android build and on-device Minecraft launch as **not verified**. Java 21 ARM64 runtime is downloaded externally and is not bundled.

## GitHub Actions APK build

The workflow is available at `.github/workflows/android.yml`. Run it from **Actions → Android APK → Run workflow** after the complete Android source and recursive submodules are committed. A successful run uploads the ARM64 debug APK as an artifact. Pushing a tag such as `v1.0.0` builds the APK and publishes it as a GitHub Release asset.

The workflow cannot build this repository until the actual Android project files (including `gradlew`, `settings.gradle` and the `app_pojavlauncher` module) are present on `main` and the required submodules resolve.

## Build command

After restoring all required submodules and configuring Android SDK platform 37 + NDK 27.3.13750724 with JDK 21:

```bash
./gradlew :app_pojavlauncher:assembleDebug
```

Expected debug APK output: `app_pojavlauncher/build/outputs/apk/debug/`.

See [INTEGRATION_STATUS.md](INTEGRATION_STATUS.md) for the audit. This repository does not claim to contain a completed APK or a verified renderer build.
