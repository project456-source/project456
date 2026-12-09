print("=== main.py v3 ===", flush=True)
import os as _os; print("file:", _os.path.abspath(__file__), flush=True)
import asyncio
import logging
import os
import subprocess
import sys
import threading          # ⬅️ BARU
import time               # ⬅️ BARU

import urllib.request, tarfile, io, re

LIB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs")
LIB_PATH = os.path.join(LIB_DIR, "usr", "lib", "x86_64-linux-gnu")

# (folder pool Debian, prefix nama package)
PKGS = [
    ("n/nspr", "libnspr4"), ("n/nss", "libnss3"), ("a/alsa-lib", "libasound2"),
    ("a/atk1.0", "libatk1.0-0"), ("a/at-spi2-core", "libatk-bridge2.0-0"),
    ("c/cups", "libcups2"), ("d/libdrm", "libdrm2"), ("m/mesa", "libgbm1"),
    ("x/libxkbcommon", "libxkbcommon0"), ("x/libxcomposite", "libxcomposite1"),
    ("x/libxdamage", "libxdamage1"), ("x/libxfixes", "libxfixes3"),
    ("x/libxrandr", "libxrandr2"), ("p/pango1.0", "libpango-1.0-0"),
    ("c/cairo", "libcairo2"), ("g/glib2.0", "libglib2.0-0"),
    ("d/dbus", "libdbus-1-3"), ("e/expat", "libexpat1"),
    ("x/libxcb", "libxcb1"), ("x/libx11", "libx11-6"),
    ("x/libxext", "libxext6"), ("x/libx11", "libx11-xcb1"),
    ("x/libxcb", "libxcb-dri3-0"), ("x/libxcb", "libxcb-shm0"),
    ("x/libxshmfence", "libxshmfence1"), ("x/libxcb", "libxcb-render0"),
    ("x/libxcb", "libxcb-shape0"), ("x/libxcb", "libxcb-sync1"),
    ("x/libxcb", "libxcb-present0"), ("x/libxcb", "libxcb-randr0"),
    ("x/libxcb", "libxcb-xfixes0"), ("x/libxcb", "libxcb-damage0"),
    ("p/pango1.0", "libpangocairo-1.0-0"), ("p/pango1.0", "libpangoft2-1.0-0"),
    ("c/cairo", "libcairo-gobject2"), ("g/graphite2", "libgraphite2-3"),
    ("h/harfbuzz", "libharfbuzz0b"), ("f/freetype", "libfreetype6"),
    ("f/fontconfig", "libfontconfig1"), ("p/pixman", "libpixman-1-0"),
    ("p/libpng1.6", "libpng16-16"), ("f/fribidi", "libfribidi0"),
    ("l/libthai", "libthai0"), ("l/libdatrie", "libdatrie1"),
    ("b/bzip2", "libbz2-1.0"), ("p/pcre2", "libpcre2-8-0"),
    ("l/libselinux", "libselinux1"), ("l/liblz4", "liblz4-1"),
    ("l/libzstd", "libzstd1"), ("s/sqlite3", "libsqlite3-0"),
    ("l/libcap", "libcap2"), ("s/systemd", "libsystemd0"),
    ("l/libgcrypt", "libgcrypt20"), ("l/libgpg-error", "libgpg-error0"),
    ("x/xz", "liblzma5"), ("f/libffi", "libffi8"),
]

def _extract_deb(data, dest):
    pos = 8  # lewatin magic !<arch>
    while pos + 60 <= len(data):
        header = data[pos:pos + 60]
        name = header[0:16].decode().strip()
        size = int(header[48:58].decode().strip())
        body = data[pos + 60:pos + 60 + size]
        pos += 60 + size + (size % 2)
        if name.startswith("data.tar"):
            mode = "r:xz" if name.endswith(".xz") else "r:gz" if name.endswith(".gz") else "r:"
            with tarfile.open(fileobj=io.BytesIO(body), mode=mode) as tf:
                try:
                    tf.extractall(dest, filter="data")
                except TypeError:
                    tf.extractall(dest)

def ensure_system_libs():
    if os.path.exists(os.path.join(LIB_PATH, "libx11-6.so")):
        return  # udah lengkap, skip
    print("🔧 Library sistem belum ada — download .deb dari Debian...", flush=True)
    os.makedirs(LIB_DIR, exist_ok=True)
    ok, fail = 0, 0
    for pool, prefix in PKGS:
        try:
            url = f"http://deb.debian.org/debian/pool/main/{pool}/"
            html = urllib.request.urlopen(url, timeout=30).read().decode()
            debs = sorted(re.findall(r'href="([^"]+)"', html))
            cand = [d for d in debs if d.startswith(prefix + "_") and d.endswith("_amd64.deb")]
            if not cand:
                print(f"  ⚠️ {prefix}: nggak ketemu di pool", flush=True)
                fail += 1
                continue
            fname = cand[-1]
            data = urllib.request.urlopen(url + fname, timeout=60).read()
            _extract_deb(data, LIB_DIR)
            ok += 1
        except Exception as e:
            print(f"  ⚠️ {prefix}: {e}", flush=True)
            fail += 1
    if os.path.isdir(LIB_PATH):
        old = os.environ.get("LD_LIBRARY_PATH", "")
        os.environ["LD_LIBRARY_PATH"] = LIB_PATH + (":" + old if old else "")
    print(f"🔧 Selesai: {ok} package kepasang, {fail} gagal. LD_LIBRARY_PATH={os.environ.get('LD_LIBRARY_PATH','')}", flush=True)

from dotenv import load_dotenv

load_dotenv()

log_file = os.getenv('LOG_FILE', 'bot_activity.log')
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding='utf-8'),
    ],
)
logger = logging.getLogger('TikTokBot')


def ensure_chromium():
    cache = os.path.expanduser('~/.cache/ms-playwright')
    if os.path.isdir(cache) and any(d.startswith('chromium') for d in os.listdir(cache)):
        logger.info("✅ Chromium sudah ada")
        return
    logger.info("⬇️ Chromium belum ada — diunduh sekarang (sekali saja)...")
    subprocess.run([sys.executable, '-m', 'playwright', 'install', 'chromium'], check=True)
    logger.info("✅ Chromium terpasang")


# ⬅️ BARU: taruh fungsi ini SETELAH ensure_chromium(), SEBELUM def main()
def auto_updater():
    here = os.path.dirname(os.path.abspath(__file__))
    while True:
        time.sleep(1800)  # 30 menit
        try:
            before = subprocess.run(["git", "rev-parse", "HEAD"],
                                    cwd=here, capture_output=True, text=True).stdout.strip()
            subprocess.run(["git", "pull", "origin", "main", "--ff-only"],
                           cwd=here, capture_output=True, text=True, timeout=120)
            after = subprocess.run(["git", "rev-parse", "HEAD"],
                                   cwd=here, capture_output=True, text=True).stdout.strip()
            if before and after and before != after:
                logger.info("🔄 Update GitHub terdeteksi, restart bot...")
                os.execv(sys.executable, [sys.executable] + sys.argv)
        except Exception as e:
            logger.warning(f"Auto-updater: {e}")


def main():
    ensure_chromium()
    from bot import TikTokBot  # import setelah logging siap
    bot = TikTokBot()
    threading.Thread(target=auto_updater, daemon=True).start()  # ⬅️ BARU: nyalakan updater
    try:
        ensure_system_libs()
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
