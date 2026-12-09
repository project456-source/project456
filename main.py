import asyncio
import logging
import os
import subprocess
import sys
import threading          # ⬅️ BARU
import time               # ⬅️ BARU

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
        asyncio.run(bot.run())
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
