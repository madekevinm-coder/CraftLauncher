# Craft Launcher

Craft Launcher is being assembled on top of the Android Minecraft Java engine maintained by [AngelAuraMC/Amethyst-Android](https://github.com/AngelAuraMC/Amethyst-Android). The engine is pinned as the `engine` Git submodule; its source and nested native dependencies are fetched recursively during checkout.

## Integrated engine baseline

- Android Minecraft Java launcher engine: Amethyst/PojavLauncher lineage.
- Android ARM64 build target: `arm64-v8a`.
- AndroidNSBypass, SDL, SDL2 compatibility layer, MioLibPatcher, and MobileGlues source are included through the upstream engine's recursive submodules.
- The upstream app includes `MobileGlues-release.aar` and its renderer integration.
- Fabric and Forge mod-loader support are present in the upstream launcher.
- The launcher has a JRE manager. JRE 17/21/25 can be downloaded by the app from upstream Amethyst OpenJDK release assets when the selected Minecraft version requires them. CI also fetches the upstream JRE 8 bootstrap artifact.
- The build script changes the visible application label to **Craft Launcher** and filters the APK to ARM64.

## Build

Run **Actions → Craft Launcher Android APK → Run workflow**.

The workflow:
1. checks out this repository and all engine submodules;
2. sets up JDK 21, Android SDK 37, and NDK 27.3.13750724;
3. fetches the upstream JRE 8 bootstrap artifact;
4. applies Craft Launcher branding and ARM64 ABI filtering;
5. builds `:app_pojavlauncher:assembleDebug`;
6. uploads `CraftLauncher-arm64-debug.apk` and its SHA-256 checksum.

Pushing a tag such as `v0.1.0` also publishes the resulting debug-signed APK as a GitHub Release asset. The debug APK is intended for sideload testing, not Play Store distribution.

## Runtime and compatibility notes

- Minecraft game files are not bundled. Sign in with an account that owns Minecraft: Java Edition and let the launcher download the game files.
- JRE 21 availability is implemented through the upstream runtime manager; the first launch of a version requiring it needs an internet connection and a runtime download.
- MobileGlues is integrated in the upstream engine, but actual rendering on a particular GPU still requires device testing.
- Upstream source advertises Fabric and Forge support. Individual mods remain version- and device-dependent.
- Account-provided online skins are expected to follow the upstream authentication/profile flow. Offline custom-skin injection has not been independently implemented or verified.

## Upstream and licensing

- Engine: [Amethyst-Android](https://github.com/AngelAuraMC/Amethyst-Android), GNU LGPLv3.
- Renderer: [MobileGlues](https://github.com/MobileGL-Dev/MobileGlues-release), GNU LGPL-2.1.
- JVM/runtime source and releases: [AngelAuraMC OpenJDK builds](https://github.com/AngelAuraMC/angelauramc-openjdk-build).
- The engine is pinned to upstream commit `9423d6054115767b56de7ed0b83ed18fc1eba3c2`. Preserve upstream copyright and license notices when redistributing.

## Verification status

The source integration and CI workflow are committed on the `integrate/amethyst-engine` branch. An APK is **not yet verified** until the GitHub Actions workflow completes successfully and the resulting APK is installed and tested on an ARM64 Android device. Minecraft launch, MobileGlues rendering, online skin display, and Fabric/Forge mod loading still require on-device acceptance tests.
