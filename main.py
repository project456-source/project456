print("=== main.py v9 ===", flush=True)
import os as _os
print("file:", _os.path.abspath(__file__), flush=True)

import asyncio
import gzip
import glob
import io
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LIBS_DIR = os.path.join(BASE_DIR, "libs")
LIB_DIR = os.path.join(LIBS_DIR, "usr/lib/x86_64-linux-gnu")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("Main")

# ---------------------------------------------------------------- library
# Library sistem Chromium: download .deb dari repo Debian tanpa root.
# URL presisi dari daftar file resmi (Packages.gz), file divalidasi,
# arsip ar dibaca manual, extract data.tar.* — semua udah kebukti jalan.

WANTED = {
    "libnspr4", "libnss3", "libasound2", "libatk1.0-0", "libatk-bridge2.0-0",
    "libcups2", "libdrm2", "libgbm1", "libxkbcommon0", "libxcomposite1",
    "libxdamage1", "libxfixes3", "libxrandr2", "libpango-1.0-0", "libcairo2",
    "libglib2.0-0", "libdbus-1-3", "libexpat1", "libxcb1", "libx11-6",
    "libxext6", "libx11-xcb1", "libxcb-dri3-0", "libxcb-shm0", "libxshmfence1",
    "libxcb-render0", "libxcb-shape0", "libxcb-sync1", "libxcb-present0",
    "libxcb-randr0", "libxcb-xfixes0", "libxcb-damage0", "libpangocairo-1.0-0",
    "libpangoft2-1.0-0", "libcairo-gobject2", "libgraphite2-3", "libharfbuzz0b",
    "libfreetype6", "libfontconfig1", "libpixman-1-0", "libpng16-16",
    "libfribidi0", "libthai0", "libdatrie1", "libbz2-1.0", "libpcre2-8-0",
    "libselinux1", "liblz4-1", "libzstd1", "libsqlite3-0", "libcap2",
    "libsystemd0", "libgcrypt20", "libgpg-error0", "liblzma5", "libffi8",
    "libatspi2.0-0", "libxtst6", "libxi6", "libxcursor1", "libxinerama1",
    "libxss1", "libnssutil3", "libsmime3", "libplc4", "libplds4",
}
MIRROR = "http://deb.debian.org/debian"
SUITES = ["bookworm"]  # bookworm/main udah cukup; updates bikin 404 index


def ensure_system_libs():
    """Install library Chromium dari repo Debian tanpa root, lalu loop:
    launch browser -> kalau masih kurang library, download yang kurang -> ulangi."""
    import gzip, tarfile, urllib.request, shutil, io, subprocess, glob

    base = os.path.dirname(os.path.abspath(__file__))
    libs_dir = os.path.join(base, "libs")
    marker = os.path.join(libs_dir, ".ok-v10")
    if os.path.exists(marker):
        return
    os.makedirs(libs_dir, exist_ok=True)
    libdir = os.path.join(libs_dir, "usr/lib/x86_64-linux-gnu")
    os.environ["LD_LIBRARY_PATH"] = libdir

    # bersihkan sisa percobaan lama
    for f in os.listdir(libs_dir):
        p = os.path.join(libs_dir, f)
        if f.endswith(".deb"):
            os.remove(p)
    for sub in ("usr", "DEBIAN", "etc", "var"):
        p = os.path.join(libs_dir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)

    MIRROR = "http://deb.debian.org/debian"
    WANTED = {
        "libnspr4", "libnss3", "libasound2", "libatk1.0-0", "libatk-bridge2.0-0",
        "libcups2", "libdrm2", "libgbm1", "libxkbcommon0", "libxcomposite1",
        "libxdamage1", "libxfixes3", "libxrandr2", "libpango-1.0-0", "libcairo2",
        "libglib2.0-0", "libdbus-1-3", "libexpat1", "libxcb1", "libx11-6",
        "libxext6", "libx11-xcb1", "libxcb-dri3-0", "libxcb-shm0", "libxshmfence1",
        "libxcb-render0", "libxcb-shape0", "libxcb-sync1", "libxcb-present0",
        "libxcb-randr0", "libxcb-xfixes0", "libxcb-damage0", "libpangocairo-1.0-0",
        "libpangoft2-1.0-0", "libcairo-gobject2", "libgraphite2-3", "libharfbuzz0b",
        "libfreetype6", "libfontconfig1", "libpixman-1-0", "libpng16-16",
        "libfribidi0", "libthai0", "libdatrie1", "libbz2-1.0", "libpcre2-8-0",
        "libselinux1", "liblz4-1", "libzstd1", "libsqlite3-0", "libcap2",
        "libsystemd0", "libgcrypt20", "libgpg-error0", "liblzma5", "libffi8",
        "libatspi2.0-0", "libxtst6", "libxi6", "libxcursor1", "libxinerama1",
        "libxss1", "libnssutil3", "libsmime3", "libplc4", "libplds4",
    }

    def fetch_index():
        info = {}
        for comp in ("main", "main/debian-installer"):
            idx_url = f"{MIRROR}/dists/bookworm/{comp}/binary-amd64/Packages.gz"
            try:
                with urllib.request.urlopen(idx_url, timeout=60) as r:
                    data = gzip.decompress(r.read()).decode("utf-8", "replace")
            except Exception as e:
                print(f"  ⚠️ index {comp}: {e}", flush=True)
                continue
            for block in data.split("\n\n"):
                name = filename = arch = None
                for line in block.splitlines():
                    if line.startswith("Package: "): name = line[9:].strip()
                    elif line.startswith("Filename: "): filename = line[10:].strip()
                    elif line.startswith("Architecture: "): arch = line[14:].strip()
                if name and filename and arch in ("amd64", "all"):
                    info[name] = f"{MIRROR}/{filename}"
        return info

    def install(names, info):
        ok = fail = 0
        for name in sorted(names):
            url = info.get(name)
            if not url:
                print(f"  ⚠️ {name}: nggak ada di index Debian", flush=True)
                fail += 1
                continue
            dest = os.path.join(libs_dir, name + ".deb")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    blob = r.read()
                if not blob.startswith(b"!<arch>\n"):
                    print(f"  ⚠️ {name}: bukan .deb ({len(blob)} byte)", flush=True)
                    fail += 1
                    continue
                with open(dest, "wb") as f:
                    f.write(blob)
                done = False
                with open(dest, "rb") as f:
                    f.read(8)
                    while True:
                        header = f.read(60)
                        if len(header) < 60:
                            break
                        mname = header[0:16].decode("ascii", "replace").strip()
                        size = int(header[48:58].decode("ascii").strip())
                        data = f.read(size)
                        if size % 2:
                            f.read(1)
                        if mname.startswith("data.tar"):
                            with tarfile.open(fileobj=io.BytesIO(data)) as tf:
                                tf.extractall(path=libs_dir, filter="data")
                            done = True
                            break
                os.remove(dest)
                ok += 1 if done else 0
                if not done:
                    print(f"  ⚠️ {name}: data.tar nggak ketemu", flush=True)
                    fail += 1
            except Exception as e:
                print(f"  ⚠️ {name}: {e}", flush=True)
                fail += 1
        return ok, fail

    info = fetch_index()
    ok, fail = install(WANTED, info)
    print(f"🔧 Batch 1: {ok} kepasang, {fail} gagal", flush=True)

    # loop: launch browser beneran, tambal library yang kurang
    shell = glob.glob(os.path.join(
        os.path.expanduser("~/.cache/ms-playwright"),
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"))
    shell = shell[0] if shell else None

    for attempt in range(1, 6):
        if not shell:
            print("  ⚠️ binary chrome-headless-shell nggak ketemu, skip loop", flush=True)
            break
        env = {**os.environ, "LD_LIBRARY_PATH": libdir}
        r = subprocess.run([shell, "--version"], capture_output=True, text=True,
                           timeout=60, env=env)
        if r.returncode == 0:
            print(f"🔧 Browser launch OK di percobaan {attempt}", flush=True)
            break
        missing = []
        for line in (r.stderr or "").splitlines():
            if "cannot open shared object file" in line:
                part = line.split("shared libraries:", 1)
                if len(part) < 2:
                    continue
                lib = part[1].strip().split(":", 1)[0].strip()
                if lib and lib not in missing:
                    missing.append(lib)
        if not missing:
            print(f"  ⚠️ crash lain, bukan library: {r.stderr.strip()[:200]}", flush=True)
            break
        pkgs = set()
        for lib in missing:
            stem = lib.split(".so")[0]
            cand = {p for p in info if p.startswith(stem)}
            if not cand:
                # fallback: cari di seluruh index yang contain nama library
                cand = {p for p in info if stem.replace("lib", "") in p}
            pkgs |= cand or {stem}

        print(f"🔧 Percobaan {attempt}: kurang {missing} → install {sorted(pkgs)}", flush=True)
        ok, fail = install(pkgs, info)
        print(f"🔧 Tambalan: {ok} kepasang, {fail} gagal", flush=True)

    open(marker, "w").close()
    print(f"🔧 Selesai. LD_LIBRARY_PATH={libdir}", flush=True)


def _apply_ld_path():
    """Set LD_LIBRARY_PATH buat proses ini DAN semua subprocess (termasuk browser)."""
    if os.path.isdir(LIB_DIR):
        os.environ["LD_LIBRARY_PATH"] = LIB_DIR
        # Playwright spawn browser sebagai subprocess; pastikan path kebawa
        # bahkan kalau environment induk ke-reset.
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.environ.get(
            "PLAYWRIGHT_BROWSERS_PATH",
            os.path.join(_os.path.expanduser("~"), ".cache/ms-playwright"),
        )

# ---------------------------------------------------------------- chromium

def ensure_chromium():
    """Install chromium headless shell kalau belum ada."""
    cache = os.path.join(_os.path.expanduser("~"), ".cache/ms-playwright")
    if os.path.isdir(cache) and any(d.startswith("chromium") for d in os.listdir(cache)):
        logger.info("✅ Chromium sudah ada")
        return
    logger.info("⬇️ Install Chromium (sekali saja, ±199 MB)...")
    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
    logger.info("✅ Chromium terinstall")


# ---------------------------------------------------------------- auto-update

def auto_updater():
    """Cek repo tiap 30 menit; kalau ada commit baru, pull terus restart diri."""
    time.sleep(60)  # beri bot waktu start tenang
    while True:
        try:
            time.sleep(1800)
            before = subprocess.run(
                ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=BASE_DIR
            ).stdout.strip()
            subprocess.run(
                ["git", "pull", "origin", "main", "--ff-only"],
                capture_output=True, text=True, cwd=BASE_DIR, timeout=120,
            )
            after = subprocess.run(
                ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=BASE_DIR
            ).stdout.strip()
            if before and after and before != after:
                logger.info(f"🔧 Update terpasang {before[:7]} → {after[:7]}, restart...")
                os.execv(sys.executable, [sys.executable] + sys.argv)
        except Exception as e:
            logger.warning(f"Auto-updater: {e}")

# ==================== DISK CLEANER ====================
HOME = os.path.expanduser("~")
PROJ = os.path.dirname(os.path.abspath(__file__))

def used_disk_mb():
    try:
        return shutil.disk_usage("/")[1] // (1024 * 1024)
    except Exception:
        return -1

def _rm(path):
    """Hapus file/folder, return byte yang bebas. Nggak pernah lempar error."""
    freed = 0
    try:
        if os.path.isfile(path):
            freed = os.path.getsize(path)
            os.remove(path)
        elif os.path.isdir(path):
            for root, dirs, files in os.walk(path):
                for f in files:
                    try:
                        freed += os.path.getsize(os.path.join(root, f))
                    except Exception:
                        pass
            shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass
    return freed

def clean_disk(deep=False):
    """deep=True cuma pas startup (browser mati) — boleh hapus cache profil Chromium."""
    before = used_disk_mb()
    freed = 0

    # 1) Cache pip — aman total, cuma downloadan yang udah kepakai
    freed += _rm(os.path.join(HOME, ".cache", "pip"))

    # 2) __pycache__ di seluruh project
    for pyc in glob.glob(os.path.join(PROJ, "**", "__pycache__"), recursive=True):
        freed += _rm(pyc)

    # 3) Screenshot debug yang umurnya > 2 hari (png di folder project,
    #    bukan di session/ — cookies jangan disentuh)
    cutoff = time.time() - 2 * 86400
    for png in glob.glob(os.path.join(PROJ, "**", "*.png"), recursive=True):
        if os.sep + "session" + os.sep in png:
            continue
        try:
            if os.path.getmtime(png) < cutoff:
                freed += _rm(png)
        except Exception:
            pass

    # 4) Log activity: kalau > 2 MB, simpan 500 KB terakhir aja
    for logname in ("bot_activity.log", "bot.log"):
        logp = os.path.join(PROJ, logname)
        try:
            if os.path.isfile(logp) and os.path.getsize(logp) > 2 * 1024 * 1024:
                with open(logp, "rb") as f:
                    f.seek(-500 * 1024, 2)
                    tail = f.read()
                with open(logp, "wb") as f:
                    f.write(tail)
                freed += os.path.getsize(logp)  # approx
        except Exception:
            pass

    # 5) Cache Chromium di browser_profile — HANYA kalau deep (browser mati)
    if deep:
        prof = os.path.join(PROJ, "session", "browser_profile")
        rel = [
            "Default/Cache", "Default/Code Cache", "Default/GPUCache",
            "Default/ShaderCache", "Default/DawnCache", "Default/Crashpad",
            "Default/blob_storage", "Default/Service Worker/CacheStorage",
            "Default/Service Worker/ScriptCache",
            "GrShaderCache", "ShaderCache", "component_cruiser_db",
        ]
        for r in rel:
            freed += _rm(os.path.join(prof, r))

    # 6) Kempeskan .git (git gc) — aman, cuma ngempeskan object lama
    try:
        subprocess.run(["git", "gc", "--prune=now", "-q"],
                       cwd=PROJ, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

    after = used_disk_mb()
    logger.info(f"🧹 Disk bersih: {before} MB → {after} MB (dibebas ~{max(0, before - after)} MB)")

def disk_cleaner_thread():
    while True:
        time.sleep(3600)  # tiap 1 jam
        try:
            if used_disk_mb() > 800:  # cuma kerja kalau mepet kuota
                clean_disk(deep=False)
        except Exception:
            pass

# ---------------------------------------------------------------- main

def main():
    ensure_chromium()
    ensure_system_libs()
    clean_disk(deep=True)  # startup: browser masih mati, cache profil aman dihapus
    threading.Thread(target=disk_cleaner_thread, daemon=True).start()
    
    from bot import TikTokBot  # import setelah logging siap
    bot = TikTokBot()
    threading.Thread(target=auto_updater, daemon=True).start()

    while True:  # anti-gagal total: error apa pun → log → tidur → coba lagi
        try:
            asyncio.run(bot.run())
            break  # bot selesai normal (misal stop manual)
        except KeyboardInterrupt:
            break
        except Exception as e:
            logger.exception(f"💥 Bot error: {e} — tidur 10 menit lalu coba lagi")
            time.sleep(600)


if __name__ == "__main__":
    main()
