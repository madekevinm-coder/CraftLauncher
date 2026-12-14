# Craft Launcher integration status

## Engine source integrated

- Upstream engine: `AngelAuraMC/Amethyst-Android`
- Pinned upstream commit: `9423d6054115767b56de7ed0b83ed18fc1eba3c2`
- Integration method: recursive Git submodule at `engine/`
- Upstream project contains the Android launcher module, JRE/LWJGL integration, Forge installer, AndroidNSBypass, SDL submodules, MioLibPatcher, and MobileGlues integration.
- `MobileGlues-release.aar` is present in the upstream app's `libs/` directory.
- Upstream JRE manager includes download support for Java 8, 17, 21, and 25; modern Minecraft versions can obtain a compatible runtime when required.
- Upstream README lists Fabric and Forge mod-loader support.

## Craft Launcher build configuration

- CI JDK: 21
- Android SDK platform: 37
- Android NDK: 27.3.13750724
- ABI filter: arm64-v8a
- Build task: `:app_pojavlauncher:assembleDebug`
- App display label patched to Craft Launcher by `scripts/prepare-engine.sh`.
- Debug APK is uploaded as a GitHub Actions artifact. A tag `v*` publishes that debug-signed APK to GitHub Releases.

## Not yet verified on a physical device

- GitHub Actions build completion and APK installation.
- Minecraft sign-in and actual game launch.
- MobileGlues renderer initialization and stable gameplay on the target GPU.
- Online account skin displayed on the in-game player model.
- Fabric/Forge mod installation and in-game loading.
- Offline custom-skin injection.

Do not describe these device-level checks as passed until they have been executed on an ARM64 Android device.

## Licensing

Amethyst is GNU LGPLv3 and MobileGlues is GNU LGPL-2.1. Keep their source references, license files, notices, and modification history available when distributing builds. Minecraft game assets are not included.
