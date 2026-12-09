print("=== main.py v9 ===", flush=True)
import os as _os
print("file:", _os.path.abspath(__file__), flush=True)

import asyncio
import gzip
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
}
MIRROR = "http://deb.debian.org/debian"
SUITES = ["bookworm"]  # bookworm/main udah cukup; updates bikin 404 index


def ensure_system_libs():
    """Download + extract library Chromium. Idempoten: skip kalau udah lengkap."""
    marker = os.path.join(LIBS_DIR, ".ok-v9")
    if os.path.exists(marker) and os.path.isdir(LIB_DIR):
        _apply_ld_path()
        logger.info("🔧 Library sistem sudah ada — skip download")
        return

    os.makedirs(LIBS_DIR, exist_ok=True)

    # 1. Bersih-bersih total: buang .deb rongsok + hasil extract lama
    for f in os.listdir(LIBS_DIR):
        p = os.path.join(LIBS_DIR, f)
        if f.endswith(".deb"):
            os.remove(p)
    for sub in ("usr", "DEBIAN", "etc", "var"):
        p = os.path.join(LIBS_DIR, sub)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)

    # 2. URL presisi dari daftar file resmi Debian
    info = {}
    for suite in SUITES:
        for comp in ("main", "main/debian-installer"):
            idx_url = f"{MIRROR}/dists/{suite}/{comp}/binary-amd64/Packages.gz"
            try:
                with urllib.request.urlopen(idx_url, timeout=60) as r:
                    data = gzip.decompress(r.read()).decode("utf-8", "replace")
            except Exception as e:
                logger.warning(f"index {suite}/{comp}: {e}")
                continue
            for block in data.split("\n\n"):
                name = filename = arch = None
                for line in block.splitlines():
                    if line.startswith("Package: "):
                        name = line[9:].strip()
                    elif line.startswith("Filename: "):
                        filename = line[10:].strip()
                    elif line.startswith("Architecture: "):
                        arch = line[14:].strip()
                if name in WANTED and filename and arch in ("amd64", "all"):
                    info[name] = f"{MIRROR}/{filename}"

    missing = WANTED - set(info)
    if missing:
        logger.warning(f"nggak ketemu di index: {sorted(missing)}")

    # 3. Download + validasi magic bytes + baca arsip ar + extract data.tar.*
    ok = fail = 0
    for name, url in sorted(info.items()):
        dest = os.path.join(LIBS_DIR, name + ".deb")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blob = r.read()
            if not blob.startswith(b"!<arch>\n"):
                head = blob[:120].decode("utf-8", "replace").replace("\n", " ")
                logger.warning(f"{name}: bukan .deb, {len(blob)} byte, awal: {head!r}")
                fail += 1
                continue
            with open(dest, "wb") as f:
                f.write(blob)
            done = False
            with open(dest, "rb") as f:
                f.read(8)  # magic "!<arch>\n"
                while True:
                    header = f.read(60)
                    if len(header) < 60:
                        break
                    mname = header[0:16].decode("ascii", "replace").strip()
                    size = int(header[48:58].decode("ascii").strip())
                    member = f.read(size)
                    if size % 2:
                        f.read(1)  # padding genap
                    if mname.startswith("data.tar"):
                        with tarfile.open(fileobj=io.BytesIO(member)) as tf:
                            tf.extractall(path=LIBS_DIR, filter="data")
                        done = True
                        break
            if not done:
                logger.warning(f"{name}: data.tar nggak ketemu di dalam .deb")
                fail += 1
                continue
            os.remove(dest)  # hemat disk: .deb udah nggak dipakai setelah extract
            ok += 1
        except Exception as e:
            fail += 1
            logger.warning(f"{name}: {e}")

    _apply_ld_path()
    if fail == 0 and os.path.isdir(LIB_DIR):
        open(marker, "w").close()
        logger.info(f"🔧 Selesai: {ok} kepasang, 0 gagal. LD_LIBRARY_PATH={LIB_DIR}")
    else:
        logger.error(f"🔧 Selesai: {ok} kepasang, {fail} gagal — marker TIDAK ditulis, "
                     f"percobaan ulang nanti")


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


def verify_libs():
    """Cek fisik: library kunci harus beneran ada di disk sebelum browser dilaunch."""
    checks = ["libnspr4.so", "libnss3.so", "libx11-6.so", "libxcb.so.1", "libgbm.so.1"]
    missing = [c for c in checks if not os.path.exists(os.path.join(LIB_DIR, c))]
    if missing:
        logger.error(f"❌ Library kunci masih kurang: {missing} — folder: {LIB_DIR}")
        return False
    logger.info(f"✅ Verifikasi library OK ({len(checks)} file kunci ada di {LIB_DIR})")
    return True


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


# ---------------------------------------------------------------- main

def main():
    ensure_chromium()
    ensure_system_libs()
    verify_libs()  # kalau library kunci kurang, error jelas di log — bukan crash misterius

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
