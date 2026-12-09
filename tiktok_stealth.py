import asyncio
import json
import logging
import os
import random
import re

from curl_cffi import requests as cf_requests
from playwright.async_api import async_playwright

logger = logging.getLogger('TikTokBot')

SEARCH_URL = "https://www.tiktok.com/search/video?q={q}"
VIDEO_RE = re.compile(r'@(?:[\w.\-]+)/video/(\d+)')


class TikTokStealth:
    def __init__(self, session_dir='session'):
        self.session_dir = session_dir
        self.cookies_path = os.path.join(session_dir, 'cookies.json')
        self.profile_dir = os.path.join(session_dir, 'browser_profile')
        os.makedirs(session_dir, exist_ok=True)
        os.makedirs(self.profile_dir, exist_ok=True)
        self.playwright = None
        self.context = None
        self.page = None

    # ---------- session ----------

    def load_cookies(self):
        if not os.path.exists(self.cookies_path):
            logger.warning("⚠️ cookies.json belum ada — harus login manual sekali")
            return False
        try:
            with open(self.cookies_path) as f:
                data = json.load(f)
            return bool(data)
        except (json.JSONDecodeError, OSError) as e:
            logger.error(f"cookies.json rusak: {e}")
            return False

    async def save_session(self):
        if not self.context:
            return
        try:
            cookies = await self.context.cookies()
            with open(self.cookies_path, 'w') as f:
                json.dump(cookies, f)
            logger.info(f"💾 Session disimpan ({len(cookies)} cookies)")
        except OSError as e:
            logger.error(f"Gagal save session: {e}")

    def keepalive_ping(self):
        """Ping ringan via curl_cffi biar session nggak basi. Ringan: 1 request."""
        try:
            r = cf_requests.get(
                "https://www.tiktok.com/",
                impersonate="chrome",
                timeout=15,
            )
            logger.info(f"📡 Keep-alive ping: HTTP {r.status_code}")
            return r.status_code == 200
        except Exception as e:
            logger.warning(f"Keep-alive gagal: {e}")
            return False

    # ---------- browser ----------
    async def start(self):
        self.playwright = await async_playwright().start()
        libs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs")
        env = {**os.environ, "LD_LIBRARY_PATH": os.path.join(libs_dir, "usr/lib/x86_64-linux-gnu")}
        self.context = await self.playwright.chromium.launch_persistent_context(
            self.profile_dir,
            headless=True,
            env=env,
            viewport={'width': 1366, 'height': 768},
            user_agent=('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                        'AppleWebKit/537.36 (KHTML, like Gecko) '
                        'Chrome/131.0.0.0 Safari/537.36'),
            locale='id-ID',
            timezone_id='Asia/Jakarta',
            args=['--no-sandbox', '--disable-dev-shm-usage',
                  '--disable-gpu', '--memory-pressure-off'],
        )
        self.page = await self.context.new_page()
        # inject cookies hasil export browser lokal
        if os.path.exists(self.cookies_path):
            try:
                with open(self.cookies_path) as f:
                    cookies = json.load(f)
                if cookies:
                    await self.context.add_cookies(cookies)
                    logger.info(f"🍪 {len(cookies)} cookies diinject ke browser")
            except (json.JSONDecodeError, OSError) as e:
                logger.error(f"Gagal inject cookies: {e}")

    async def stop(self):
        await self.save_session()
        try:
            if self.context:
                await self.context.close()
            if self.playwright:
                await self.playwright.stop()
        except Exception as e:
            logger.warning(f"Stop browser: {e}")
        self.context = self.page = None
        self.playwright = None

    # ---------- aksi ----------

    async def search_videos(self, keyword, max_videos=10):
        """Buka halaman search, tunggu hasil render, tarik link video dari DOM."""
        url = SEARCH_URL.format(q=keyword.replace(' ', '+'))
        found = []
        try:
            await self.page.goto(url, wait_until='domcontentloaded', timeout=45000)
            # tunggu list hasil search beneran render
            try:
                await self.page.wait_for_selector(
                    'div[data-e2e="search-video-list"], '
                    'div[data-e2e="search-top-view-item"], '
                    'ul li a[href*="/video/"]',
                    timeout=15000)
            except Exception:
                pass
            for _ in range(5):
                await self.page.wait_for_timeout(random.randint(1500, 2500))
                hrefs = await self.page.eval_on_selector_all(
                    'a[href*="/video/"]',
                    "els => els.map(e => e.getAttribute('href'))")
                for h in hrefs or []:
                    m = re.search(r'/video/(\d{15,22})', h or '')
                    if m and m.group(1) not in found:
                        found.append(m.group(1))
                if len(found) >= max_videos:
                    break
                await self.page.mouse.wheel(0, random.randint(800, 1500))
            if not found:
                # debug: simpan potongan HTML buat dibacanya
                html = await self.page.content()
                with open(f"debug_html_{keyword.replace(' ', '_')}.html", "w") as f:
                    f.write(html)
                logger.error(
                    f"🔍 '{keyword}': 0 video dari DOM — HTML disimpan "
                    f"({len(html)} byte), URL: {self.page.url}")
            else:
                logger.info(f"🔍 '{keyword}': ketemu {len(found)} video")
        except Exception as e:
            logger.error(f"Search '{keyword}' gagal: {e}")
        return found[:max_videos]

    async def open_video(self, video_id):
        url = f"https://www.tiktok.com/video/{video_id}"
        await self.page.goto(url, wait_until='domcontentloaded', timeout=45000)
        await self.page.wait_for_timeout(random.randint(2000, 4000))

    async def watch_and_scroll(self):
        """Nonton dulu bentar + scroll — perilaku manusia sebelum komen."""
        await self.page.wait_for_timeout(random.randint(4000, 9000))
        await self.page.mouse.wheel(0, random.randint(300, 700))
        await self.page.wait_for_timeout(random.randint(1500, 3500))

    async def post_comment(self, video_id, text):
        """Komen lewat kolom input asli. Tunggu input muncul, screenshot kalau gagal."""
        try:
            box = self.page.locator(
                'div[contenteditable="true"][data-e2e="comment-input"], '
                'div[contenteditable="true"][role="textbox"], '
                'div[contenteditable="true"][data-e2e="comment-input-box"]'
            ).first
            try:
                await box.wait_for(state="visible", timeout=20000)
            except Exception:
                # kolom input nggak muncul — screenshot buat bukti apa halamannya
                shot = f"debug_fail_{video_id}.png"
                try:
                    await self.page.screenshot(path=shot)
                except Exception:
                    pass
                logger.error(
                    f"Komen di {video_id} gagal: comment input nggak muncul "
                    f"(URL sekarang: {self.page.url}) — screenshot: {shot}"
                )
                return False
            await box.click(timeout=10000)
            await self.page.wait_for_timeout(random.randint(400, 900))
            await box.press_sequentially(text, delay=random.randint(40, 110))
            await self.page.wait_for_timeout(random.randint(600, 1400))
            btn = self.page.locator('button[data-e2e="comment-post-button"]').first
            await btn.click(timeout=8000)
            await self.page.wait_for_timeout(random.randint(1500, 3000))
            logger.info(f"💬 Komen terkirim di video {video_id}")
            return True
        except Exception as e:
            logger.error(f"Komen di {video_id} gagal: {e}")
            return False
