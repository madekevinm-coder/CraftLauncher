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
        if (mCraftWebView == null) return;
        StringBuilder call = new StringBuilder("window.CraftLauncher && window.CraftLauncher.")
                .append(callback).append("(");
        for (int i = 0; i < args.length; i++) {
            if (i > 0) call.append(",");
            call.append(args[i]);
        }
        call.append(");");
        final String javascript = call.toString();
        mCraftWebView.post(() -> mCraftWebView.evaluateJavascript(javascript, null));
    }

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

# Native Android image chooser for WebView file inputs, disable browser copy menus,
# and force the launcher itself to open in landscape as requested.
python3 - <<'PY'
from pathlib import Path
p = Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/LauncherActivity.java")
s = p.read_text()
imports = [
    "import android.content.Intent;",
    "import android.net.Uri;",
    "import android.webkit.ValueCallback;",
]
anchor = "package net.kdt.pojavlaunch;"
missing = [x for x in imports if x not in s]
s = s.replace(anchor, anchor + "\n" + "\n".join(missing), 1)
field_anchor = "private WebView mCraftWebView;"
if field_anchor not in s: raise SystemExit("WebView field anchor missing")
s = s.replace(field_anchor, field_anchor + """
    private ValueCallback<Uri[]> mCraftFileChooser;
    private static final int CRAFT_FILE_CHOOSER_REQUEST = 48120;
""", 1)
s = s.replace(
    "mCraftWebView.setWebChromeClient(new WebChromeClient());",
    """mCraftWebView.setWebChromeClient(new WebChromeClient() {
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
        mCraftWebView.setOnLongClickListener(view -> true);""", 1)
result_anchor = "protected void onDestroy() {"
if result_anchor not in s: raise SystemExit("onDestroy anchor missing for chooser result")
s = s.replace(result_anchor, """@Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == CRAFT_FILE_CHOOSER_REQUEST && mCraftFileChooser != null) {
            Uri[] result = resultCode == RESULT_OK && data != null && data.getData() != null
                    ? new Uri[]{data.getData()} : null;
            mCraftFileChooser.onReceiveValue(result);
            mCraftFileChooser = null;
        }
    }

    """ + result_anchor, 1)
# The launcher is landscape immediately, including first startup.
needle = "super.onCreate(savedInstanceState);"
if s.count(needle) != 1: raise SystemExit("onCreate anchor is not unique")
s = s.replace(needle, needle + """
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
""", 1)
p.write_text(s)
PY

# Add progress observation for the JRE unpack/download phase.
python3 - <<'PY'
from pathlib import Path
p=Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/LauncherActivity.java")
s=p.read_text()
line="ProgressKeeper.addListener(ProgressLayout.DOWNLOAD_MINECRAFT, mCraftProgressListener);"
if line not in s: raise SystemExit("Minecraft progress listener registration missing")
s=s.replace(line, line+"\n        ProgressKeeper.addListener(ProgressLayout.UNPACK_RUNTIME, mCraftProgressListener);", 1)
line="ProgressKeeper.removeListener(ProgressLayout.DOWNLOAD_MINECRAFT, mCraftProgressListener);"
if line not in s: raise SystemExit("Minecraft progress listener removal missing")
s=s.replace(line, line+"\n        ProgressKeeper.removeListener(ProgressLayout.UNPACK_RUNTIME, mCraftProgressListener);", 1)
p.write_text(s)
PY

# Verify the official ARM64 Java 21 archive before extraction; retry bad/incomplete downloads.
python3 - <<'PY'
from pathlib import Path
p=Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/NewJREUtil.java")
s=p.read_text()
helper = """
    private static String sha256File(File file) throws IOException {
        try {
            java.security.MessageDigest digest = java.security.MessageDigest.getInstance("SHA-256");
            try (FileInputStream input = new FileInputStream(file)) {
                byte[] buffer = new byte[65536];
                int count;
                while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
            }
            StringBuilder hex = new StringBuilder();
            for (byte value : digest.digest()) hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
            return hex.toString();
        } catch (java.security.NoSuchAlgorithmException error) {
            throw new IOException("SHA-256 is unavailable", error);
        }
    }

"""
anchor="    /**\n     * @return whether installation was successful or not\n     */\n    private static void tryDownloadRuntime"
if anchor not in s: raise SystemExit("JRE download method anchor missing")
s=s.replace(anchor, helper+anchor, 1)
old="""            DownloadUtils.downloadFileMonitored(
                    getJreSource(javaVersion, arch),
                    outputFile,
                    null,
                    monitor
            );
            String jreName = "External-" + javaVersion;"""
new="""            int attempts = 0;
            while (true) {
                if (outputFile.exists() && !outputFile.delete())
                    throw new IOException("Cannot remove incomplete Java runtime archive");
                try {
                    DownloadUtils.downloadFileMonitored(
                            getJreSource(javaVersion, arch), outputFile, null, monitor);
                    if (javaVersion == 21 && "arm64".equals(arch)) {
                        final long expectedSize = 28675516L;
                        final String expectedSha256 = "8d41ec401ee59f7722df60ed991f81ad146e130452804bfdd8a05d3436f7bbfe";
                        if (outputFile.length() != expectedSize
                                || !expectedSha256.equals(sha256File(outputFile))) {
                            throw new IOException("Java 21 ARM64 archive failed integrity verification");
                        }
                    }
                    break;
                } catch (IOException downloadError) {
                    if (outputFile.exists()) outputFile.delete();
                    attempts++;
                    if (attempts >= 3) throw downloadError;
                    Log.w("NewJREAuto", "Java runtime download attempt " + attempts + " failed; retrying", downloadError);
                }
            }
            String jreName = "External-" + javaVersion;"""
if old not in s: raise SystemExit("JRE download block changed; refusing unsafe patch")
s=s.replace(old,new,1)
p.write_text(s)

# Install Modrinth downloads into the real Minecraft mods directory and support removal.
python3 - <<'PY'
from pathlib import Path
p=Path("engine/app_pojavlauncher/src/main/java/net/kdt/pojavlaunch/LauncherActivity.java")
s=p.read_text()
imports=[
 "import java.net.HttpURLConnection;",
 "import java.net.URL;",
 "import java.io.InputStream;",
 "import java.util.concurrent.ExecutorService;",
 "import java.util.concurrent.Executors;",
]
anchor="package net.kdt.pojavlaunch;"
s=s.replace(anchor,anchor+"\n"+"\n".join(x for x in imports if x not in s),1)
field="private WebView mCraftWebView;"
if field not in s: raise SystemExit("WebView field missing for mod download executor")
s=s.replace(field,field+"\n    private final ExecutorService mCraftModExecutor = Executors.newSingleThreadExecutor();",1)
anchor="""        @JavascriptInterface
        public void showMessage(String message) {"""
methods=r'''
        @JavascriptInterface
        public void downloadFile(String fileUrl, String fileName, String downloadId, String contentType) {
            if (fileUrl == null || fileName == null || downloadId == null
                    || !fileName.matches("[A-Za-z0-9._-]{1,180}")
                    || !fileName.toLowerCase(java.util.Locale.ROOT).endsWith(".jar")
                    || !("mod".equals(contentType))) {
                notifyCraftUi("onDownloadError", JSONObject.quote(downloadId), JSONObject.quote("File mod tidak valid."));
                return;
            }
            mCraftModExecutor.execute(() -> {
                HttpURLConnection connection = null;
                File partial = null;
                try {
                    URL url = new URL(fileUrl);
                    if (!"https".equalsIgnoreCase(url.getProtocol())
                            || !("cdn.modrinth.com".equalsIgnoreCase(url.getHost())
                                || url.getHost().endsWith(".modrinth.com"))) {
                        throw new IOException("Sumber unduhan mod tidak diizinkan.");
                    }
                    File mods = new File(Tools.DIR_GAME_NEW, "mods");
                    if (!mods.exists() && !mods.mkdirs()) throw new IOException("Folder mods tidak dapat dibuat.");
                    File target = new File(mods, fileName);
                    partial = new File(mods, fileName + ".part");
                    connection = (HttpURLConnection) url.openConnection();
                    connection.setConnectTimeout(20000);
                    connection.setReadTimeout(30000);
                    connection.setInstanceFollowRedirects(true);
                    connection.setRequestProperty("User-Agent", "CraftLauncher/0.1");
                    connection.connect();
                    int status = connection.getResponseCode();
                    if (status < 200 || status >= 300) throw new IOException("HTTP " + status);
                    long total = connection.getContentLengthLong();
                    try (InputStream input = connection.getInputStream();
                         FileOutputStream output = new FileOutputStream(partial)) {
                        byte[] buffer = new byte[65536];
                        long received = 0;
                        int count;
                        while ((count = input.read(buffer)) != -1) {
                            output.write(buffer, 0, count);
                            received += count;
                            notifyCraftUi("onDownloadProgress", JSONObject.quote(downloadId),
                                    Long.toString(received), Long.toString(total));
                        }
                        output.flush();
                        if (total > 0 && received != total) throw new IOException("Unduhan tidak lengkap.");
                    }
                    if (target.exists() && !target.delete()) throw new IOException("File mod lama tidak dapat diganti.");
                    if (!partial.renameTo(target)) throw new IOException("Gagal menyimpan file mod.");
                    notifyCraftUi("onDownloadComplete", JSONObject.quote(downloadId), Long.toString(target.length()));
                } catch (Throwable error) {
                    if (partial != null && partial.exists()) partial.delete();
                    notifyCraftUi("onDownloadError", JSONObject.quote(downloadId),
                            JSONObject.quote(String.valueOf(error.getMessage())));
                } finally {
                    if (connection != null) connection.disconnect();
                }
            });
        }

        @JavascriptInterface
        public boolean deleteModFile(String fileName) {
            if (fileName == null || !fileName.matches("[A-Za-z0-9._-]{1,180}")
                    || !fileName.toLowerCase(java.util.Locale.ROOT).endsWith(".jar")) return false;
            try {
                File mods = new File(Tools.DIR_GAME_NEW, "mods");
                File target = new File(mods, fileName);
                return target.isFile() && target.getCanonicalFile().getParentFile().equals(mods.getCanonicalFile())
                        && target.delete();
            } catch (IOException error) {
                android.util.Log.e("CraftLauncher", "Failed to delete mod", error);
                return false;
            }
        }

'''
if anchor not in s: raise SystemExit("Bridge insertion anchor missing")
s=s.replace(anchor,methods+anchor,1)
p.write_text(s)
print("Added real Modrinth JAR download and delete operations in Minecraft/mods.")
PY

print("Added verified/retried Java 21 ARM64 download and native Android image chooser.")
PY


# Native Android image picker, landscape startup, disabled WebView copy menu,
# verified Java 21 archive download, and real Modrinth mod file operations.
source = JAVA.read_text()
extra_imports = [
    "import android.content.Intent;",
    "import android.net.Uri;",
    "import android.webkit.ValueCallback;",
    "import java.net.HttpURLConnection;",
    "import java.net.URL;",
    "import java.io.InputStream;",
    "import java.util.concurrent.ExecutorService;",
    "import java.util.concurrent.Executors;",
]
source = source.replace(package_line, package_line + "\n" + "\n".join(
    imp for imp in extra_imports if imp not in source), 1)

webview_field = "private WebView mCraftWebView;"
if webview_field not in source:
    raise SystemExit("CraftLauncher WebView field missing.")
source = source.replace(webview_field, webview_field + """
    private ValueCallback<Uri[]> mCraftFileChooser;
    private static final int CRAFT_FILE_CHOOSER_REQUEST = 48120;
    private final ExecutorService mCraftModExecutor = Executors.newSingleThreadExecutor();
""", 1)

source = source.replace(
    "mCraftWebView.setWebChromeClient(new WebChromeClient());",
    """mCraftWebView.setWebChromeClient(new WebChromeClient() {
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
        mCraftWebView.setOnLongClickListener(view -> true);""", 1)
if "public boolean onShowFileChooser" not in source:
    raise SystemExit("Android image picker integration failed.")

oncreate = "super.onCreate(savedInstanceState);"
if source.count(oncreate) != 1:
    raise SystemExit("Unexpected onCreate layout; cannot set landscape safely.")
source = source.replace(oncreate, oncreate + """
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
""", 1)

destroy_anchor = "protected void onDestroy() {"
if destroy_anchor not in source:
    raise SystemExit("onDestroy anchor missing.")
source = source.replace(destroy_anchor, """@Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == CRAFT_FILE_CHOOSER_REQUEST && mCraftFileChooser != null) {
            Uri[] result = resultCode == RESULT_OK && data != null && data.getData() != null
                    ? new Uri[]{data.getData()} : null;
            mCraftFileChooser.onReceiveValue(result);
            mCraftFileChooser = null;
        }
    }

    """ + destroy_anchor, 1)

# Expose runtime extraction/download progress to the UI as well as Minecraft file progress.
runtime_listener = "ProgressKeeper.addListener(ProgressLayout.DOWNLOAD_MINECRAFT, mCraftProgressListener);"
if runtime_listener not in source: raise SystemExit("Download progress listener anchor missing.")
source = source.replace(runtime_listener, runtime_listener + "\n        ProgressKeeper.addListener(ProgressLayout.UNPACK_RUNTIME, mCraftProgressListener);", 1)
runtime_remove = "ProgressKeeper.removeListener(ProgressLayout.DOWNLOAD_MINECRAFT, mCraftProgressListener);"
if runtime_remove not in source: raise SystemExit("Download progress removal anchor missing.")
source = source.replace(runtime_remove, runtime_remove + "\n        ProgressKeeper.removeListener(ProgressLayout.UNPACK_RUNTIME, mCraftProgressListener);", 1)

bridge_anchor = """        @JavascriptInterface
        public void showMessage(String message) {"""
if bridge_anchor not in source: raise SystemExit("Bridge insertion anchor missing.")
bridge_methods = r'''
        @JavascriptInterface
        public void downloadFile(String fileUrl, String fileName, String downloadId, String contentType) {
            if (fileUrl == null || fileName == null || downloadId == null
                    || !fileName.matches("[A-Za-z0-9._-]{1,180}")
                    || !fileName.toLowerCase(java.util.Locale.ROOT).endsWith(".jar")
                    || !"mod".equals(contentType)) {
                notifyCraftUi("onDownloadError", JSONObject.quote(downloadId), JSONObject.quote("File mod tidak valid."));
                return;
            }
            mCraftModExecutor.execute(() -> {
                HttpURLConnection connection = null;
                File partial = null;
                try {
                    URL url = new URL(fileUrl);
                    if (!"https".equalsIgnoreCase(url.getProtocol())
                            || !("cdn.modrinth.com".equalsIgnoreCase(url.getHost())
                                || url.getHost().endsWith(".modrinth.com"))) {
                        throw new IOException("Sumber unduhan mod tidak diizinkan.");
                    }
                    File mods = new File(Tools.DIR_GAME_NEW, "mods");
                    if (!mods.exists() && !mods.mkdirs()) throw new IOException("Folder mods tidak dapat dibuat.");
                    File target = new File(mods, fileName);
                    partial = new File(mods, fileName + ".part");
                    connection = (HttpURLConnection) url.openConnection();
                    connection.setConnectTimeout(20000);
                    connection.setReadTimeout(30000);
                    connection.setInstanceFollowRedirects(true);
                    connection.setRequestProperty("User-Agent", "CraftLauncher/0.1");
                    connection.connect();
                    int status = connection.getResponseCode();
                    if (status < 200 || status >= 300) throw new IOException("HTTP " + status);
                    long total = connection.getContentLengthLong();
                    try (InputStream input = connection.getInputStream();
                         FileOutputStream output = new FileOutputStream(partial)) {
                        byte[] buffer = new byte[65536];
                        long received = 0;
                        int count;
                        while ((count = input.read(buffer)) != -1) {
                            output.write(buffer, 0, count);
                            received += count;
                            notifyCraftUi("onDownloadProgress", JSONObject.quote(downloadId),
                                    Long.toString(received), Long.toString(total));
                        }
                        output.flush();
                        if (total > 0 && received != total) throw new IOException("Unduhan tidak lengkap.");
                    }
                    if (target.exists() && !target.delete()) throw new IOException("File mod lama tidak dapat diganti.");
                    if (!partial.renameTo(target)) throw new IOException("Gagal menyimpan file mod.");
                    notifyCraftUi("onDownloadComplete", JSONObject.quote(downloadId), Long.toString(target.length()));
                } catch (Throwable error) {
                    if (partial != null && partial.exists()) partial.delete();
                    notifyCraftUi("onDownloadError", JSONObject.quote(downloadId),
                            JSONObject.quote(String.valueOf(error.getMessage())));
                } finally {
                    if (connection != null) connection.disconnect();
                }
            });
        }

        @JavascriptInterface
        public boolean deleteModFile(String fileName) {
            if (fileName == null || !fileName.matches("[A-Za-z0-9._-]{1,180}")
                    || !fileName.toLowerCase(java.util.Locale.ROOT).endsWith(".jar")) return false;
            try {
                File mods = new File(Tools.DIR_GAME_NEW, "mods");
                File target = new File(mods, fileName);
                return target.isFile() && target.getCanonicalFile().getParentFile().equals(mods.getCanonicalFile())
                        && target.delete();
            } catch (IOException error) {
                android.util.Log.e("CraftLauncher", "Failed to delete mod", error);
                return false;
            }
        }

'''
source = source.replace(bridge_anchor, bridge_methods + bridge_anchor, 1)
JAVA.write_text(source)

# Validate Java 21 ARM64 archive before extraction; retry partial/corrupt downloads.
jre = APP / "src/main/java/net/kdt/pojavlaunch/NewJREUtil.java"
if not jre.is_file(): raise SystemExit("NewJREUtil.java missing.")
js = jre.read_text()
helper = """
    private static String sha256File(File file) throws IOException {
        try {
            java.security.MessageDigest digest = java.security.MessageDigest.getInstance("SHA-256");
            try (FileInputStream input = new FileInputStream(file)) {
                byte[] buffer = new byte[65536];
                int count;
                while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
            }
            StringBuilder hex = new StringBuilder();
            for (byte value : digest.digest()) hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
            return hex.toString();
        } catch (java.security.NoSuchAlgorithmException error) {
            throw new IOException("SHA-256 is unavailable", error);
        }
    }

"""
jre_anchor = "    /**\n     * @return whether installation was successful or not\n     */\n    private static void tryDownloadRuntime"
if jre_anchor not in js: raise SystemExit("JRE method anchor missing.")
js = js.replace(jre_anchor, helper + jre_anchor, 1)
old = """            DownloadUtils.downloadFileMonitored(
                    getJreSource(javaVersion, arch),
                    outputFile,
                    null,
                    monitor
            );
            String jreName = "External-" + javaVersion;"""
new = """            int attempts = 0;
            while (true) {
                if (outputFile.exists() && !outputFile.delete())
                    throw new IOException("Cannot remove incomplete Java runtime archive");
                try {
                    DownloadUtils.downloadFileMonitored(
                            getJreSource(javaVersion, arch), outputFile, null, monitor);
                    if (javaVersion == 21 && "arm64".equals(arch)) {
                        final long expectedSize = 28675516L;
                        final String expectedSha256 = "8d41ec401ee59f7722df60ed991f81ad146e130452804bfdd8a05d3436f7bbfe";
                        if (outputFile.length() != expectedSize
                                || !expectedSha256.equals(sha256File(outputFile))) {
                            throw new IOException("Java 21 ARM64 archive failed integrity verification");
                        }
                    }
                    break;
                } catch (IOException downloadError) {
                    if (outputFile.exists()) outputFile.delete();
                    attempts++;
                    if (attempts >= 3) throw downloadError;
                    Log.w("NewJREAuto", "Java runtime download attempt " + attempts + " failed; retrying", downloadError);
                }
            }
            String jreName = "External-" + javaVersion;"""
if old not in js: raise SystemExit("JRE download block changed; refusing unsafe patch.")
js = js.replace(old, new, 1)
jre.write_text(js)

print("Integrated native skin picker, Java 21 archive verification/retry, landscape startup, no WebView copy menu, and mod install/delete.")
