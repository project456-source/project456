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
        """Buka halaman search, potret SEMUA respons JSON, extrak ID video."""
        url = SEARCH_URL.format(q=keyword.replace(' ', '+'))
        hrefs = []
        responses = []

        def on_response(resp):
            try:
                ct = resp.headers.get('content-type', '')
                if 'json' in ct or 'javascript' in ct:
                    responses.append(resp)
            except Exception:
                pass

        self.page.on('response', on_response)
        try:
            await self.page.goto(url, wait_until='domcontentloaded', timeout=45000)
            for _ in range(10):
                await self.page.wait_for_timeout(1500)
                for resp in responses:
                    try:
                        body = await resp.text()
                    except Exception:
                        continue
                    if len(body) < 500:
                        continue
                    body = body.replace('\\/', '/')
                    # 1) path lengkap /@user/video/ID — paling bagus
                    for m in re.finditer(r'/(@[\w.\-]+)/video/(\d{15,22})', body):
                        full = f"{m.group(1)}/video/{m.group(2)}"
                        if full not in hrefs:
                            hrefs.append(full)
                    # 2) field ID mentah di JSON search result
                    for m in re.finditer(
                        r'"(?:aw_id|itemId|id|awemeId|video_id)"\s*:\s*"?(\d{15,22})"?', body
                    ):
                        full = f"/video/{m.group(1)}"
                        if full not in hrefs:
                            hrefs.append(full)
                    if len(hrefs) >= max_videos:
                        break
                if len(hrefs) >= max_videos:
                    break
                await self.page.mouse.wheel(0, random.randint(800, 1500))

            tag = keyword.replace(' ', '_')
            if not hrefs:
                with open(f"debug_search_{tag}.txt", "w") as f:
                    f.write(f"URL akhir: {self.page.url}\n")
                    f.write(f"{len(responses)} respons JSON ketangkep\n")
                    for resp in responses:
                        try:
                            body = await resp.text()
                        except Exception:
                            body = "(gagal dibaca)"
                        if len(body) >= 500:
                            f.write(f"\n=== {resp.url[:250]} ({len(body)} byte) ===\n")
                            f.write(body[:2000] + "\n")
                logger.error(
                    f"🔍 '{keyword}': 0 video — debug_search_{tag}.txt "
                    f"({len(responses)} respons JSON)"
                )
            else:
                logger.info(f"🔍 '{keyword}': ketemu {len(hrefs)} video")
        except Exception as e:
            logger.error(f"Search '{keyword}' gagal: {e}")
        finally:
            try:
                self.page.remove_listener('response', on_response)
            except Exception:
                pass
        return hrefs[:max_videos]
          
    async def open_video(self, video_path):
        """video_path bisa ID doang atau '/@user/video/ID'."""
        if video_path.startswith('@') or video_path.startswith('/'):
            url = f"https://www.tiktok.com{video_path if video_path.startswith('/') else '/' + video_path}"
        else:
            url = f"https://www.tiktok.com/video/{video_path}"
        await self.page.goto(url, wait_until='domcontentloaded', timeout=45000)
        await self.page.wait_for_timeout(random.randint(2000, 4000))
        final = self.page.url
        if '/404' in final:
            logger.warning(f"❌ 404 beneran: dibuka {url} → mendarat di {final}")
            return False
        logger.info(f"✅ Buka video OK: {final}")
        return True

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
