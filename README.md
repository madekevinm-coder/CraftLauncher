# Craft Launcher

Craft Launcher is being assembled on top of the Android Minecraft Java engine maintained by [AngelAuraMC/Amethyst-Android](https://github.com/AngelAuraMC/Amethyst-Android). The pinned engine source is fetched recursively by the build workflow, so this repository remains the public project/release hub rather than duplicating the entire upstream engine tree.

## Engine baseline

- Upstream Android Minecraft Java engine: Amethyst/PojavLauncher lineage.
- Pinned source commit: `9423d6054115767b56de7ed0b83ed18fc1eba3c2` on `v3_openjdk`.
- Android ARM64 target: `arm64-v8a`.
- AndroidNSBypass, SDL, SDL2 compatibility layer, MioLibPatcher, and MobileGlues source are fetched as recursive upstream dependencies.
- The upstream app includes `MobileGlues-release.aar` and renderer integration.
- Fabric and Forge mod-loader support are present in the upstream launcher.
- The upstream JRE manager can download Java 17, 21, and 25 when a Minecraft version requires them. CI also downloads the JRE 8 bootstrap artifact.

## Build

Run **Actions → Craft Launcher Android APK → Run workflow**.

The workflow fetches the pinned engine and native dependencies, installs JDK 21 / Android SDK 37 / NDK 27.3.13750724, downloads the upstream JRE 8 bootstrap artifact, patches the app label to **Craft Launcher**, filters to ARM64, and builds:

```bash
cd engine
./gradlew --no-daemon :app_pojavlauncher:assembleDebug
```

The installable debug APK and SHA-256 checksum are uploaded as the `CraftLauncher-arm64-debug` workflow artifact. Pushing a tag such as `v0.1.0` also publishes the debug-signed APK as a GitHub Release asset. This debug APK is for sideload testing, not Play Store distribution.

## Runtime and compatibility notes

- Minecraft game files are not bundled. Sign in with an account that owns Minecraft: Java Edition and let the launcher download the game files.
- Java 21 is obtained through the upstream runtime manager when required; the first run of a version requiring it needs internet access for the runtime download.
- MobileGlues is integrated in the upstream engine, but actual rendering on a particular GPU still requires device testing.
- Upstream source advertises Fabric and Forge support. Individual mods remain version- and device-dependent.
- Account-provided online skins are expected to follow the upstream authentication/profile flow. Offline custom-skin injection has not been independently implemented or verified.
- The current build uses the proven upstream native launcher UI as its engine baseline. The earlier WebView prototype is not yet merged into the in-game launch flow.

## Upstream and licensing

- Engine: [Amethyst-Android](https://github.com/AngelAuraMC/Amethyst-Android), GNU LGPLv3.
- Renderer: [MobileGlues](https://github.com/MobileGL-Dev/MobileGlues-release), GNU LGPL-2.1.
- JVM/runtime builds: [AngelAuraMC OpenJDK builds](https://github.com/AngelAuraMC/angelauramc-openjdk-build).
- Keep upstream copyright, license files, and notices available when redistributing.

## Verification status

The engine fetch script and CI build workflow are committed on the `integrate/amethyst-engine` branch. An APK is **not yet verified** until the workflow completes successfully and the APK is installed and tested on an ARM64 Android device. Minecraft launch, MobileGlues rendering, online skin display, and Fabric/Forge mod loading still require device acceptance tests.
