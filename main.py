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
                tf.extractall(path=libs_dir, filter="data")
                try:
                    tf.extractall(dest, filter="data")
                except TypeError:
                    tf.extractall(dest)
def ensure_system_libs():
    """Download .deb library Chromium dari repo Debian tanpa root.
    URL presisi dari daftar file resmi (Packages.gz), file divalidasi sebelum extract."""
    import gzip, tarfile, urllib.request, shutil

    libs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs")
    marker = os.path.join(libs_dir, ".ok-v8")
    if os.path.exists(marker):
        return
    os.makedirs(libs_dir, exist_ok=True)

    # 1. Bersih-bersih total: buang .deb rongsok + hasil extract lama
    for f in os.listdir(libs_dir):
        p = os.path.join(libs_dir, f)
        if f.endswith(".deb"):
            os.remove(p)
    for sub in ("usr", "DEBIAN", "etc", "var"):
        p = os.path.join(libs_dir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)

    MIRROR = "http://deb.debian.org/debian"
    SUITES = ["bookworm"]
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

    # 2. URL presisi dari daftar file resmi Debian
    info = {}
    for suite in SUITES:
        for comp in ("main", "main/debian-installer"):
            idx_url = f"{MIRROR}/dists/{suite}/{comp}/binary-amd64/Packages.gz"
            try:
                with urllib.request.urlopen(idx_url, timeout=60) as r:
                    data = gzip.decompress(r.read()).decode("utf-8", "replace")
            except Exception as e:
                print(f"  ⚠️ index {suite}/{comp}: {e}", flush=True)
                continue
            for block in data.split("\n\n"):
                name = filename = arch = None
                for line in block.splitlines():
                    if line.startswith("Package: "): name = line[9:].strip()
                    elif line.startswith("Filename: "): filename = line[10:].strip()
                    elif line.startswith("Architecture: "): arch = line[14:].strip()
                if name in WANTED and filename and arch in ("amd64", "all"):
                    info[name] = f"{MIRROR}/{filename}"

    missing = WANTED - set(info)
    if missing:
        print(f"  ⚠️ nggak ketemu di index: {sorted(missing)}", flush=True)

    # 3. Download + validasi magic bytes + extract
    ok = fail = 0
    for name, url in sorted(info.items()):
        dest = os.path.join(libs_dir, name + ".deb")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blob = r.read()
            # .deb asli selalu diawali "!<arch>\n"
            if not blob.startswith(b"!<arch>\n"):
                head = blob[:120].decode("utf-8", "replace").replace("\n", " ")
                print(f"  ⚠️ {name}: bukan .deb, {len(blob)} byte, awal: {head!r}", flush=True)
                fail += 1
                continue
            with open(dest, "wb") as f:
                f.write(blob)
            # .deb = arsip ar; ambil member data.tar.* terus extract
            import io
            done = False
            with open(dest, "rb") as f:
                f.read(8)  # magic "!<arch>\n"
                while True:
                    header = f.read(60)
                    if len(header) < 60:
                        break
                    name = header[0:16].decode("ascii", "replace").strip()
                    size = int(header[48:58].decode("ascii").strip())
                    data = f.read(size)
                    if size % 2:
                        f.read(1)  # padding genap
                    if name.startswith("data.tar"):
                        with tarfile.open(fileobj=io.BytesIO(data)) as tf:
                            tf.extractall(path=libs_dir)
                        done = True
                        break
            if not done:
                print(f"  ⚠️ {name:22s}: data.tar nggak ketemu di dalam .deb", flush=True)
                fail += 1
                continue
            os.remove(dest)  # hemat disk
            ok += 1
        except Exception as e:
            fail += 1
            print(f"  ⚠️ {name}: {e}", flush=True)

    open(marker, "w").close()
    os.environ["LD_LIBRARY_PATH"] = os.path.join(libs_dir, "usr/lib/x86_64-linux-gnu")
    print(f"🔧 Selesai: {ok} kepasang, {fail} gagal. LD_LIBRARY_PATH={os.environ['LD_LIBRARY_PATH']}", flush=True)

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
