import asyncio
import logging
import os
import subprocess
import sys
import threading          # ⬅️ BARU
import time               # ⬅️ BARU

import shutil, subprocess

def ensure_system_libs():
    """Pasang library Chromium yang hilang. Jalan sekali per start."""
    marker = "/usr/lib/x86_64-linux-gnu/libnspr4.so"
    if os.path.exists(marker):
        return  # udah ada, skip
    print("🔧 Library sistem belum lengkap, coba pasang...", flush=True)
    print(subprocess.run(["id"], capture_output=True, text=True).stdout.strip(), flush=True)
    print(subprocess.run(["cat", "/etc/os-release"], capture_output=True, text=True).stdout.splitlines()[:2], flush=True)
    if shutil.which("apt-get"):
        subprocess.run(["apt-get", "update", "-y"], capture_output=True, text=True)
        r = subprocess.run(["apt-get", "install", "-y",
            "libnspr4", "libnss3", "libasound2t64", "libatk1.0-0",
            "libatk-bridge2.0-0", "libcups2", "libdrm2", "libgbm1",
            "libxkbcommon0", "libxcomposite1", "libxdamage1", "libxfixes3",
            "libxrandr2", "libpango-1.0-0", "libcairo2"],
            capture_output=True, text=True)
        print((r.stdout or "")[-1500:], flush=True)
        print((r.stderr or "")[-500:], flush=True)
    elif shutil.which("apk"):
        subprocess.run(["apk", "update"], capture_output=True, text=True)
        r = subprocess.run(["apk", "add", "--no-cache",
            "nspr", "nss", "alsa-lib", "atk", "atk-probe", "cups-libs",
            "libdrm", "mesa-gl", "libxkbcommon", "libxcomposite",
            "libxdamage", "libxfixes", "libxrandr", "pango", "cairo",
            "glib", "ttf-freefont"], capture_output=True, text=True)
        print((r.stdout or "")[-1500:], flush=True)
        print((r.stderr or "")[-500:], flush=True)
    else:
        print("⚠️ Nggak ada apt-get maupun apk di container ini.", flush=True)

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
