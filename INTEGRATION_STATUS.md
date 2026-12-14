# Craft Launcher integration status

## Engine source

- Upstream engine: `AngelAuraMC/Amethyst-Android`
- Pinned ref: `v3_openjdk`
- Pinned commit: `9423d6054115767b56de7ed0b83ed18fc1eba3c2`
- Fetch method: `scripts/fetch-engine.sh` clones the source and initializes all nested native submodules.
- The upstream project contains the Android launcher, JRE/LWJGL integration, Forge installer, AndroidNSBypass, SDL, SDL2 compatibility, MioLibPatcher, and MobileGlues integration.
- `MobileGlues-release.aar` is present in the upstream app's `libs/` directory.
- Upstream JRE manager supports downloading Java 8, 17, 21, and 25; the CI bootstrap downloads the JRE 8 artifact.
- Upstream README lists Fabric and Forge mod-loader support.

## Build configuration

- CI JDK: 21
- Android SDK platform: 37
- Android NDK: 27.3.13750724
- ABI filter: arm64-v8a
- Build task: `:app_pojavlauncher:assembleDebug`
- App display label patched to Craft Launcher by `scripts/prepare-engine.sh`.
- Debug APK and SHA-256 checksum are uploaded as a GitHub Actions artifact.
- A tag `v*` publishes the debug-signed APK to GitHub Releases.

## Not yet verified on a physical device

- GitHub Actions build completion and APK installation.
- Minecraft sign-in and actual game launch.
- MobileGlues renderer initialization and stable gameplay on the target GPU.
- Online account skin displayed on the in-game player model.
- Fabric/Forge mod installation and in-game loading.
- Offline custom-skin injection.
- The earlier WebView prototype is not yet merged into the native engine UI.

Do not describe these device-level checks as passed until executed on an ARM64 Android device.

## Licensing

Amethyst is GNU LGPLv3 and MobileGlues is GNU LGPL-2.1. Preserve their source references, license files, notices, and modification history when distributing builds. Minecraft game assets are not included.
