#!/usr/bin/env python3
from pathlib import Path
import re, shutil

ROOT = Path.cwd()
ENGINE = ROOT / "engine"
APP = ENGINE / "app_pojavlauncher"
JAVA = APP / "src/main/java/net/kdt/pojavlaunch/LauncherActivity.java"
ASSETS = APP / "src/main/assets"
UI = ROOT / "ui"

if not (UI / "index.html").is_file() or not (UI / "craft_launcher_logo.png").is_file():
    raise SystemExit("CraftLauncher UI/logo assets are missing.")
if not JAVA.is_file():
    raise SystemExit("Pinned Amethyst LauncherActivity.java was not found.")

ASSETS.mkdir(parents=True, exist_ok=True)
shutil.copy2(UI / "index.html", ASSETS / "index.html")
shutil.copy2(UI / "craft_launcher_logo.png", ASSETS / "craft_launcher_logo.png")

# Keep the CraftLauncher identity in the Android app icon slots too.
for folder in (APP / "src/main/res").glob("mipmap-*"):
    if folder.is_dir():
        for name in ("ic_launcher.png", "ic_launcher_round.png"):
            target = folder / name
            if target.exists():
                shutil.copy2(UI / "craft_launcher_logo.png", target)

source = JAVA.read_text()
# The engine Activity is retained, but the user-facing launcher must never expose upstream branding or system bars.
source = source.replace("return getResources().getConfiguration().orientation == ORIENTATION_PORTRAIT;", "return true;")
source = source.replace("public boolean setFullscreen() {\n        return false;\n    }", "public boolean setFullscreen() {\n        return true;\n    }")
fullscreen = """getWindow().getDecorView().setSystemUiVisibility(
        View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION |
        View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
        View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);"""
if "SYSTEM_UI_FLAG_IMMERSIVE_STICKY" not in source:
    source = source.replace("super.onCreate(savedInstanceState);", "super.onCreate(savedInstanceState);\n        " + fullscreen, 1)
if "public boolean setFullscreen() {\n        return true;\n    }" not in source:
    raise SystemExit("Could not enable immersive CraftLauncher Activity.")
if "class CraftLauncherBridge" in source:
    print("CraftLauncher native bridge already integrated; assets refreshed.")
    raise SystemExit(0)

imports = [
    "import android.content.pm.ActivityInfo;",
    "import android.graphics.Color;",
    "import android.view.ViewGroup;",
    "import android.webkit.JavascriptInterface;",
    "import android.webkit.WebChromeClient;",
    "import android.webkit.WebView;",
    "import android.webkit.WebViewClient;",
    "import android.widget.FrameLayout;",
    "import net.kdt.pojavlaunch.progresskeeper.ProgressListener;",
    "import net.kdt.pojavlaunch.progresskeeper.ProgressKeeper;",
    "import net.kdt.pojavlaunch.lifecycle.ContextAwareDoneListener;",
    "import net.kdt.pojavlaunch.tasks.AsyncMinecraftDownloader;",
    "import net.kdt.pojavlaunch.tasks.AsyncVersionList;",
    "import net.kdt.pojavlaunch.tasks.MinecraftDownloader;",
    "import net.kdt.pojavlaunch.value.launcherprofiles.LauncherProfiles;",
    "import net.kdt.pojavlaunch.value.launcherprofiles.MinecraftProfile;",
    "import net.kdt.pojavlaunch.value.MinecraftAccount;",
    "import org.json.JSONArray;",
    "import net.kdt.pojavlaunch.prefs.screens.LauncherPreferenceJavaFragment;",
    "import net.kdt.pojavlaunch.prefs.screens.LauncherPreferenceVideoFragment;",
    "import net.kdt.pojavlaunch.prefs.LauncherPreferences;",
    "import net.kdt.pojavlaunch.multirt.Runtime;",
    "import net.kdt.pojavlaunch.multirt.MultiRTUtils;",
    "import org.json.JSONObject;",
    "import android.util.Base64;",
    "import java.io.FileOutputStream;",
    "import java.nio.charset.StandardCharsets;",
]
package_line = "package net.kdt.pojavlaunch;"
if package_line not in source:
    raise SystemExit("LauncherActivity package declaration not found.")
missing_imports = [imp for imp in imports if imp not in source]
source = source.replace(package_line, package_line + "\n\n" + "\n".join(missing_imports), 1)

field_anchor = "public static final String SETTING_FRAGMENT_TAG = \"SETTINGS_FRAGMENT\";"
fields = r'''
    private WebView mCraftWebView;
    private boolean mCraftGameLaunchPending = false;

    private final ProgressListener mCraftProgressListener = new ProgressListener() {
        @Override public void onProgressStarted() {
            notifyCraftUi("onInstallProgress", "0", JSONObject.quote("Menyiapkan unduhan Minecraft..."));
        }
        @Override public void onProgressUpdated(int progress, int resid, Object... values) {
            String message = "";
            try {
                if (resid != -1) message = getString(resid, values);
                else if (values != null && values.length > 0 && values[0] != null) message = String.valueOf(values[0]);
            } catch (Throwable ignored) {}
            notifyCraftUi("onInstallProgress", String.valueOf(progress), JSONObject.quote(message));
        }
        @Override public void onProgressEnded() {}
    };

    private void notifyCraftUi(String callback, String... args) {
        final WebView target = mCraftWebView;
        if (target == null || isFinishing()) return;
        StringBuilder call = new StringBuilder("window.CraftLauncher && window.CraftLauncher.")
                .append(callback).append("(");
        for (int i = 0; i < args.length; i++) {
            if (i > 0) call.append(",");
            call.append(args[i]);
        }
        call.append(");");
        final String javascript = call.toString();
        target.post(() -> {
            // The Activity may be destroyed while an asynchronous download callback is pending.
            if (mCraftWebView != target || isFinishing()) return;
            try {
                target.evaluateJavascript(javascript, null);
            } catch (Throwable error) {
                android.util.Log.w("CraftLauncher", "Skipping UI callback after WebView shutdown", error);
            }
        });
    }

    private final ProgressListener mCraftRuntimeProgressListener = new ProgressListener() {
        @Override public void onProgressStarted() {
            notifyCraftUi("onRuntimeProgress", "0", JSONObject.quote("Menyiapkan Java Runtime..."));
        }
        @Override public void onProgressUpdated(int progress, int resid, Object... values) {
            String message = "";
            try {
                if (resid != -1) message = getString(resid, values);
                else if (values != null && values.length > 0 && values[0] != null) message = String.valueOf(values[0]);
            } catch (Throwable ignored) {}
            notifyCraftUi("onRuntimeProgress", String.valueOf(progress), JSONObject.quote(message));
        }
        @Override public void onProgressEnded() {}
    };

    private final androidx.fragment.app.FragmentManager.FragmentLifecycleCallbacks mCraftAuthCallback =
            new androidx.fragment.app.FragmentManager.FragmentLifecycleCallbacks() {
        @Override public void onFragmentResumed(androidx.fragment.app.FragmentManager fm,
                                                androidx.fragment.app.Fragment fragment) {
            if (fragment instanceof MainMenuFragment && mCraftWebView != null) {
                mCraftWebView.setVisibility(View.VISIBLE);
                fm.unregisterFragmentLifecycleCallbacks(this);
            }
        }
    };

    private void requestCraftMicrosoftLogin() {
        if (mCraftWebView != null) mCraftWebView.setVisibility(View.GONE);
        getSupportFragmentManager().registerFragmentLifecycleCallbacks(mCraftAuthCallback, true);
        ExtraCore.setValue(ExtraConstants.SELECT_AUTH_METHOD, true);
    }

    private void setupCraftLauncherUi() {
        mCraftWebView = new WebView(this);
        mCraftWebView.setBackgroundColor(Color.rgb(243, 245, 241));
        mCraftWebView.getSettings().setJavaScriptEnabled(true);
        mCraftWebView.getSettings().setDomStorageEnabled(true);
        mCraftWebView.getSettings().setAllowFileAccess(true);
        mCraftWebView.getSettings().setAllowContentAccess(true);
        mCraftWebView.getSettings().setJavaScriptCanOpenWindowsAutomatically(false);
        mCraftWebView.setWebChromeClient(new WebChromeClient());
        mCraftWebView.setWebViewClient(new WebViewClient());
        mCraftWebView.addJavascriptInterface(new CraftLauncherBridge(), "AndroidLauncher");
        ViewGroup decor = (ViewGroup) getWindow().getDecorView();
        decor.addView(mCraftWebView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        mCraftWebView.loadUrl("file:///android_asset/index.html");
        ProgressKeeper.addListener(ProgressLayout.DOWNLOAD_MINECRAFT, mCraftProgressListener);
        ProgressKeeper.addListener(ProgressLayout.UNPACK_RUNTIME, mCraftRuntimeProgressListener);
    }

    private void beginCraftMinecraftDownload(String requestedVersion, String requestedLoader) {
        if (requestedVersion == null || !requestedVersion.matches("[A-Za-z0-9._-]{1,64}")) {
            notifyCraftUi("onInstallError", JSONObject.quote("Versi Minecraft tidak valid."));
            return;
        }
        if (requestedLoader != null && !requestedLoader.equalsIgnoreCase("vanilla")) {
            notifyCraftUi("onInstallError", JSONObject.quote("Pemasangan awal melalui tombol Mulai memakai Vanilla. Pasang Fabric/Forge melalui pengelola mod setelah versi dasar tersedia."));
            return;
        }
        if (mAccountSpinner.getSelectedAccount() == null) {
            notifyCraftUi("onInstallError", JSONObject.quote("Buat dan simpan akun lokal Craft Launcher terlebih dahulu."));
            return;
        }
        final String normalized = AsyncMinecraftDownloader.normalizeVersionId(requestedVersion);
        JMinecraftVersionList.Version versionInfo = AsyncMinecraftDownloader.getListedVersion(normalized);
        if (versionInfo == null && Tools.isOnline(this)) {
            notifyCraftUi("onInstallProgress", "0", JSONObject.quote("Memuat daftar versi resmi Minecraft..."));
            new AsyncVersionList().getVersionList(versions -> {
                ExtraCore.setValue(ExtraConstants.RELEASE_TABLE, versions);
                runOnUiThread(() -> beginCraftMinecraftDownload(requestedVersion, requestedLoader));
            }, false);
            return;
        }

        try {
            LauncherProfiles.load();
            String profileKey = LauncherPreferences.DEFAULT_PREF.getString(
                    LauncherPreferences.PREF_KEY_CURRENT_PROFILE, "");
            if (profileKey == null || !LauncherProfiles.mainProfileJson.profiles.containsKey(profileKey)) {
                profileKey = LauncherProfiles.mainProfileJson.profiles.keySet().iterator().next();
                LauncherPreferences.DEFAULT_PREF.edit()
                        .putString(LauncherPreferences.PREF_KEY_CURRENT_PROFILE, profileKey).apply();
            }
            MinecraftProfile profile = LauncherProfiles.mainProfileJson.profiles.get(profileKey);
            if (profile == null) throw new IllegalStateException("Profil Minecraft tidak tersedia.");
            profile.lastVersionId = normalized;
            LauncherProfiles.write();
        } catch (Throwable error) {
            notifyCraftUi("onInstallError", JSONObject.quote("Gagal menyiapkan profil: " + error.getMessage()));
            return;
        }

        notifyCraftUi("onInstallProgress", "0", JSONObject.quote("Menyiapkan " + normalized + " · mengunduh file resmi Minecraft..."));
        final ContextAwareDoneListener autoLaunch = new ContextAwareDoneListener(this, normalized);
        new MinecraftDownloader().start(this, versionInfo, normalized, new AsyncMinecraftDownloader.DoneListener() {
            @Override public void onDownloadDone() {
                notifyCraftUi("onInstallComplete", JSONObject.quote("Unduhan selesai. Membuka Minecraft " + normalized + "..."));
                autoLaunch.onDownloadDone();
            }
            @Override public void onDownloadFailed(Throwable error) {
                notifyCraftUi("onInstallError", JSONObject.quote("Unduhan gagal: " + String.valueOf(error.getMessage())));
                autoLaunch.onDownloadFailed(error);
            }
        });
    }

    private final class CraftLauncherBridge {
        private boolean ensureLocalAccount(String username) {
            if (username == null || !username.matches("[A-Za-z0-9_]{3,16}")) {
                notifyCraftUi("onInstallError", JSONObject.quote("Nama akun lokal harus 3–16 karakter."));
                return false;
            }
            MinecraftAccount selected = mAccountSpinner.getSelectedAccount();
            if (selected != null && selected.isLocal() && username.equals(selected.username)) return true;

            // Use the engine local-account storage; never open the upstream login UI.
            ExtraCore.setValue(ExtraConstants.MOJANG_LOGIN_TODO, new String[]{username, ""});
            selected = mAccountSpinner.getSelectedAccount();
            if (selected == null || !selected.isLocal() || !username.equals(selected.username)) {
                notifyCraftUi("onInstallError", JSONObject.quote("Gagal membuat akun lokal di penyimpanan Minecraft."));
                return false;
            }
            return true;
        }

        @JavascriptInterface
        public void installMinecraft(String version, String loader, String progressCallback,
                                     String completeCallback, String errorCallback, String offlineName) {
            runOnUiThread(() -> {
                if (ensureLocalAccount(offlineName)) beginCraftMinecraftDownload(version, loader);
            });
        }

        @JavascriptInterface
        public void launchMinecraft(String version, String loader, String offlineName) {
            runOnUiThread(() -> {
                if (ensureLocalAccount(offlineName)) beginCraftMinecraftDownload(version, loader);
            });
        }

        @JavascriptInterface
        public void setImmersiveLandscape(boolean enabled) {
            runOnUiThread(() -> {
                mCraftGameLaunchPending = enabled;
                setRequestedOrientation(enabled ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                        : ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
                if (enabled) {
                    getWindow().getDecorView().setSystemUiVisibility(
                            View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                                    | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
                } else {
                    getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
                }
            });
        }

        @JavascriptInterface
        public String getRuntimeInfo() {
            try {
                LauncherProfiles.load();
                String selected = Tools.getSelectedRuntime(LauncherProfiles.getCurrentProfile());
                JSONArray installed = new JSONArray();
                for (Runtime runtime : MultiRTUtils.getInstalledRuntimes()) {
                    JSONObject item = new JSONObject();
                    item.put("name", runtime.name);
                    item.put("javaVersion", runtime.javaVersion);
                    item.put("architecture", runtime.arch);
                    item.put("selected", runtime.name.equals(selected));
                    installed.put(item);
                }
                JSONObject result = new JSONObject();
                result.put("architecture", Architecture.archAsString(Architecture.getDeviceArchitecture()));
                result.put("installed", installed);
                return result.toString();
            } catch (Throwable error) {
                return "{\\"error\\":" + JSONObject.quote(String.valueOf(error.getMessage())) + "}";
            }
        }

        @JavascriptInterface
        public String getMemoryInfo() {
            try {
                int total = Tools.getTotalDeviceMemory(LauncherActivity.this);
                int max = (Architecture.is32BitsDevice() || total < 2048)
                        ? Math.min(1024, total) : total - (total < 3064 ? 800 : 1024);
                int min = getResources().getInteger(R.integer.memory_seekbar_min);
                JSONObject result = new JSONObject();
                result.put("total", total);
                result.put("minimum", min);
                result.put("maximum", Math.max(min, max));
                result.put("allocated", LauncherPreferences.PREF_RAM_ALLOCATION);
                return result.toString();
            } catch (Throwable error) {
                return "{\\"error\\":" + JSONObject.quote(String.valueOf(error.getMessage())) + "}";
            }
        }

        @JavascriptInterface
        public boolean setMemoryAllocation(int requestedMb) {
            try {
                int total = Tools.getTotalDeviceMemory(LauncherActivity.this);
                int max = (Architecture.is32BitsDevice() || total < 2048)
                        ? Math.min(1024, total) : total - (total < 3064 ? 800 : 1024);
                int min = getResources().getInteger(R.integer.memory_seekbar_min);
                int value = Math.max(min, Math.min(Math.max(min, max), requestedMb));
                LauncherPreferences.PREF_RAM_ALLOCATION = value;
                LauncherPreferences.DEFAULT_PREF.edit().putInt("allocation", value).apply();
                notifyCraftUi("onRamSaved", String.valueOf(value));
                return true;
            } catch (Throwable error) {
                android.util.Log.e("CraftLauncher", "Failed to save RAM allocation", error);
                return false;
            }
        }

        @JavascriptInterface
        public void downloadJavaRuntime(int javaVersion) {
            if (!NewJREUtil.isJavaVersionAvailableForDownload(javaVersion)) {
                notifyCraftUi("onRuntimeError", JSONObject.quote("Versi Java tidak tersedia."));
                return;
            }
            Thread worker = new Thread(() -> {
                try {
                    Runtime runtime = NewJREUtil.downloadExternalRuntime(LauncherActivity.this, javaVersion);
                    LauncherProfiles.load();
                    MinecraftProfile profile = LauncherProfiles.getCurrentProfile();
                    if (profile == null) throw new IllegalStateException("Profil Minecraft aktif tidak ditemukan.");
                    profile.javaDir = Tools.LAUNCHERPROFILES_RTPREFIX + runtime.name;
                    LauncherProfiles.write();
                    notifyCraftUi("onRuntimeComplete", JSONObject.quote("Java " + runtime.javaVersion
                            + " ARM/runtime " + runtime.arch + " berhasil dipasang dan dipilih."));
                } catch (Throwable error) {
                    android.util.Log.e("CraftLauncher", "Java runtime installation failed", error);
                    notifyCraftUi("onRuntimeError", JSONObject.quote(String.valueOf(error.getMessage())));
                }
            }, "CraftLauncher-JRE-" + javaVersion);
            worker.start();
        }

        @JavascriptInterface
        public boolean selectJavaRuntime(int javaVersion) {
            try {
                Runtime runtime = MultiRTUtils.forceReread("External-" + javaVersion);
                if (runtime.versionString == null || runtime.javaVersion != javaVersion
                        || Architecture.archAsInt(runtime.arch) != Architecture.getDeviceArchitecture()) return false;
                LauncherProfiles.load();
                MinecraftProfile profile = LauncherProfiles.getCurrentProfile();
                if (profile == null) return false;
                profile.javaDir = Tools.LAUNCHERPROFILES_RTPREFIX + runtime.name;
                LauncherProfiles.write();
                notifyCraftUi("onRuntimeComplete", JSONObject.quote("Java " + javaVersion + " dipilih."));
                return true;
            } catch (Throwable error) {
                android.util.Log.e("CraftLauncher", "Could not select Java runtime", error);
                return false;
            }
        }

        @JavascriptInterface
        public void openNativeVideoSettings() {
            runOnUiThread(() -> {
                if (mCraftWebView != null) mCraftWebView.setVisibility(View.GONE);
                getSupportFragmentManager().registerFragmentLifecycleCallbacks(mCraftAuthCallback, true);
                Tools.swapFragment(LauncherActivity.this, LauncherPreferenceVideoFragment.class, "CRAFT_VIDEO_SETTINGS", null);
            });
        }

        @JavascriptInterface
        public void openNativeJavaSettings() {
            runOnUiThread(() -> {
                if (mCraftWebView != null) mCraftWebView.setVisibility(View.GONE);
                getSupportFragmentManager().registerFragmentLifecycleCallbacks(mCraftAuthCallback, true);
                Tools.swapFragment(LauncherActivity.this, LauncherPreferenceJavaFragment.class, "CRAFT_JAVA_SETTINGS", null);
            });
        }

        @JavascriptInterface
        public boolean saveLocalSkin(String username, String base64Png) {
            if (username == null || !username.matches("[A-Za-z0-9_]{3,16}")
                    || base64Png == null || base64Png.length() > 3_000_000) return false;
            try {
                byte[] png = Base64.decode(base64Png, Base64.DEFAULT);
                if (png.length < 8 || png.length > 2_000_000
                        || (png[0] & 0xff) != 0x89 || png[1] != 0x50
                        || png[2] != 0x4e || png[3] != 0x47) return false;
                File skinDirectory = new File(Tools.DIR_GAME_NEW, "CustomSkinLoader/LocalSkin/skins");
                if (!skinDirectory.exists() && !skinDirectory.mkdirs()) return false;
                File skinFile = new File(skinDirectory, username + ".png");
                try (FileOutputStream output = new FileOutputStream(skinFile)) {
                    output.write(png); output.flush();
                }
                File config = new File(Tools.DIR_GAME_NEW, "CustomSkinLoader/CustomSkinLoader.json");
                File configDirectory = config.getParentFile();
                if (configDirectory != null && !configDirectory.exists()) configDirectory.mkdirs();
                if (!config.exists()) {
                    String json = "{\"enable\":true,\"loadlist\":[{\"name\":\"LocalSkin\",\"type\":\"Legacy\",\"root\":\"LocalSkin/\"}]}";
                    try (FileOutputStream output = new FileOutputStream(config)) {
                        output.write(json.getBytes(StandardCharsets.UTF_8)); output.flush();
                    }
                }
                return skinFile.isFile() && skinFile.length() == png.length;
            } catch (Throwable error) {
                android.util.Log.e("CraftLauncher", "Failed to save local skin", error);
                return false;
            }
        }

        @JavascriptInterface
        public void showMessage(String message) {
            runOnUiThread(() -> Toast.makeText(LauncherActivity.this,
                    message == null ? "" : message.substring(0, Math.min(180, message.length())),
                    Toast.LENGTH_SHORT).show());
        }
    }
'''
if field_anchor not in source:
    raise SystemExit("LauncherActivity field insertion anchor not found.")
source = source.replace(field_anchor, field_anchor + "\n" + fields, 1)

oncreate_anchor = "mProgressLayout.observe(ProgressLayout.DOWNLOAD_VERSION_LIST);"
if source.count(oncreate_anchor) != 1:
    raise SystemExit("LauncherActivity onCreate integration anchor not unique.")
source = source.replace(oncreate_anchor, oncreate_anchor + "\n        setupCraftLauncherUi();", 1)

destroy_anchor = "protected void onDestroy() {"
if destroy_anchor not in source:
    raise SystemExit("LauncherActivity onDestroy anchor not found.")
source = source.replace(destroy_anchor, destroy_anchor + """
        ProgressKeeper.removeListener(ProgressLayout.DOWNLOAD_MINECRAFT, mCraftProgressListener);
        ProgressKeeper.removeListener(ProgressLayout.UNPACK_RUNTIME, mCraftRuntimeProgressListener);
        if (mCraftWebView != null) {
            if (mCraftWebView.getParent() instanceof ViewGroup) ((ViewGroup) mCraftWebView.getParent()).removeView(mCraftWebView);
            mCraftWebView.loadUrl("about:blank");
            mCraftWebView.destroy();
            mCraftWebView = null;
        }
""", 1)

JAVA.write_text(source)

# Local/offline accounts must still download a missing version when online.
DOWNLOADER = APP / "src/main/java/net/kdt/pojavlaunch/tasks/MinecraftDownloader.java"
if not DOWNLOADER.is_file():
    raise SystemExit("Pinned MinecraftDownloader.java was not found.")
downloader_source = DOWNLOADER.read_text()
old_condition = "if(isLocalProfile || !isOnline) {"
if old_condition in downloader_source:
    downloader_source = downloader_source.replace(old_condition, "if(!isOnline) {", 1)
elif "if(!isOnline) {" not in downloader_source:
    raise SystemExit("MinecraftDownloader local-profile branch changed; refusing unsafe patch.")
DOWNLOADER.write_text(downloader_source)

# Keep launcher UI orientation normal; request immersive landscape only for gameplay.
on_resume_anchor = "protected void onResume() {\n        super.onResume();"
if source.count(on_resume_anchor) != 1:
    raise SystemExit("LauncherActivity onResume anchor not unique.")
source = source.replace(on_resume_anchor, on_resume_anchor + """
        if (mCraftGameLaunchPending) {
            mCraftGameLaunchPending = false;
            setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED);
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_VISIBLE);
        }
""", 1)
JAVA.write_text(source)


# Native Android image chooser, landscape startup, and disable WebView long-press copy.
source = JAVA.read_text()
extra_imports = [
    "import android.content.Intent;",
    "import android.net.Uri;",
    "import android.webkit.ValueCallback;",
]
source = source.replace(package_line, package_line + "\n" + "\n".join(
    imp for imp in extra_imports if imp not in source), 1)

webview_field = "private WebView mCraftWebView;"
if webview_field not in source:
    raise SystemExit("CraftLauncher WebView field missing.")
source = source.replace(webview_field, webview_field + """
    private ValueCallback<Uri[]> mCraftFileChooser;
    private static final int CRAFT_FILE_CHOOSER_REQUEST = 48120;
""", 1)

old_client = "mCraftWebView.setWebChromeClient(new WebChromeClient());"
new_client = """mCraftWebView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView webView, ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (mCraftFileChooser != null) mCraftFileChooser.onReceiveValue(null);
                mCraftFileChooser = callback;
                Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("image/*");
                try {
                    startActivityForResult(Intent.createChooser(intent, "Pilih skin Minecraft"),
                            CRAFT_FILE_CHOOSER_REQUEST);
                    return true;
                } catch (Throwable error) {
                    mCraftFileChooser = null;
                    callback.onReceiveValue(null);
                    android.util.Log.e("CraftLauncher", "Unable to open image picker", error);
                    return false;
                }
            }
        });
        mCraftWebView.setLongClickable(false);
        mCraftWebView.setOnLongClickListener(view -> true);"""
if old_client not in source:
    raise SystemExit("WebChromeClient anchor missing or already changed.")
source = source.replace(old_client, new_client, 1)

oncreate = "super.onCreate(savedInstanceState);"
if source.count(oncreate) != 1:
    raise SystemExit("Unexpected onCreate layout; cannot set landscape safely.")
source = source.replace(oncreate, oncreate + """
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
""", 1)

destroy_anchor = "protected void onDestroy() {"
if destroy_anchor not in source:
    raise SystemExit("onDestroy anchor missing.")
result_handler = """protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == CRAFT_FILE_CHOOSER_REQUEST && mCraftFileChooser != null) {
            Uri[] result = resultCode == RESULT_OK && data != null && data.getData() != null
                    ? new Uri[]{data.getData()} : null;
            mCraftFileChooser.onReceiveValue(result);
            mCraftFileChooser = null;
        }
    }

    """
source = source.replace(destroy_anchor, result_handler + destroy_anchor, 1)
JAVA.write_text(source)
print("Added native Android image picker, landscape startup, and disabled WebView long-press menu.")
