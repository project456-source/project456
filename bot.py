import asyncio
import logging
import os
import random
import signal

from dotenv import load_dotenv

from database import Database, today_wib
from scheduler import BotScheduler
from tiktok_stealth import TikTokStealth
from utils import human_delay, human_scroll, load_variants, pick_variant, validate_config

logger = logging.getLogger('TikTokBot')


class TikTokBot:
    def __init__(self):
        load_dotenv()
        validate_config()
        self.keywords = [k.strip() for k in os.getenv('KEYWORDS', '').split(',') if k.strip()]
        self.variants = load_variants()
        self.daily_limit = int(os.getenv('DAILY_LIMIT', '25'))
        self.max_per_window = int(os.getenv('MAX_COMMENTS_PER_WINDOW', '6'))
        self.min_delay = int(os.getenv('MIN_DELAY', '90'))
        self.max_delay = int(os.getenv('MAX_DELAY', '240'))
        self.db = Database()
        self.scheduler = BotScheduler()
        self.stealth = TikTokStealth(os.getenv('SESSION_DIR', 'session'))
        self.last_variant = None
        self.consecutive_failures = 0
        self._stop = False
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, self._handle_signal)

    def _handle_signal(self, signum, frame):
        logger.info(f"🛑 Sinyal {signum} — berhenti dengan rapi")
        self._stop = True

    async def run(self):
        logger.info("🚀 Bot v2 start — mode 24 jam, aksi sesuai window")
        if not self.stealth.load_cookies():
            logger.warning("⚠️ Belum ada session. Login manual sekali di browser, "
                           "simpan cookies ke session/cookies.json, lalu restart.")
        self.stealth.keepalive_ping()

        while not self._stop:
            if self.scheduler.is_active_now():
                await self._run_window()
            else:
                await self.scheduler.wait_until_next_window()

        await self.stealth.stop()
        self.db.close()
        logger.info("👋 Bot berhenti")

    async def _run_window(self):
        today = today_wib()
        count = self.db.get_today_count()
        if count >= self.daily_limit:
            logger.info(f"✅ Limit harian {self.daily_limit} tercapai ({today})")
            await self.scheduler.wait_until_next_window()
            return

        budget = min(self.max_per_window, self.daily_limit - count)
        logger.info(f"🔥 Window aktif — budget {budget} komentar hari ini")

        await self.stealth.start()
        try:
            for keyword in self.keywords:
                if self._stop or budget <= 0:
                    break
                videos = await self.stealth.search_videos(keyword)
                for video_id in videos:
                    if self._stop or budget <= 0:
                        break
                    if self.db.has_commented(video_id):
                        continue
                    ok = await self._comment_video(video_id, keyword)
                    if ok:
                        budget -= 1
                        self.db.bump_today_count()
                        self.consecutive_failures = 0
                    else:
                        self.consecutive_failures += 1
                        if self.consecutive_failures >= 2:
                            wait = random.randint(1800, 3600)
                            logger.warning(f"🧊 {self.consecutive_failures}x gagal — cooldown {wait//60} menit")
                            await asyncio.sleep(wait)
                            self.consecutive_failures = 0
                    await human_delay(self.min_delay, self.max_delay)
        finally:
            await self.stealth.stop()  # browser TUTUP → RAM balik

        left = self.scheduler.seconds_left_in_window()
        if left > 0 and not self._stop:
            logger.info(f"⏳ Sisa window {left//60} menit — tidur dulu")
            await asyncio.sleep(min(left, 1800))

    async def _comment_video(self, video_id, keyword):
        try:
            await self.stealth.open_video(video_id)
            await self.stealth.watch_and_scroll()
            idx, text = pick_variant(self.variants, self.last_variant)
            self.last_variant = idx
            ok = await self.stealth.post_comment(video_id, text)
            if ok:
                self.db.add_comment(video_id, keyword, text)
                await self.stealth.save_session()
                logger.info(f"✅ {self.db.get_today_count()}/{self.daily_limit} | "
                            f"https://www.tiktok.com/@user/video/{video_id}")
            return ok
        except Exception as e:
            logger.error(f"Video {video_id} error: {e}")
            return False
