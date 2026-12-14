#!/usr/bin/env bash
set -euo pipefail

ENGINE_URL="https://github.com/AngelAuraMC/Amethyst-Android.git"
ENGINE_REF="v3_openjdk"
ENGINE_COMMIT="9423d6054115767b56de7ed0b83ed18fc1eba3c2"

if [[ -e engine ]]; then
  echo "Refusing to overwrite existing engine/ directory." >&2
  exit 1
fi

git clone --no-checkout --branch "$ENGINE_REF" --single-branch "$ENGINE_URL" engine
git -C engine checkout --detach "$ENGINE_COMMIT"
git -C engine submodule sync --recursive
git -C engine submodule update --init --recursive

test -f engine/app_pojavlauncher/build.gradle
test -f engine/app_pojavlauncher/libs/MobileGlues-release.aar
test -f engine/androidnsbypass/src/main/cpp/CMakeLists.txt
echo "Pinned Amethyst engine and recursive native dependencies are ready."
