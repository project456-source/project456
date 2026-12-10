import asyncio
import json
import logging
import os
import random
import re
import urllib.parse
import requests as _rq

import base64 as _b64

async def kirim_screenshot(page, nama):
    """Upload screenshot ke beberapa host cadangan; terakhir ke repo GitHub sendiri."""
    try:
        data = await page.screenshot()
        # coba 1: tmpfiles.org
        try:
            r = _rq.post(
                "https://tmpfiles.org/api/v1/upload",
                files={"file": (f"{nama}.png", data, "image/png")},
                timeout=30,
            )
            if '"url"' in r.text:
                link = r.text.split('"url":"')[1].split('"')[0]
                link = link.replace("tmpfiles.org/", "tmpfiles.org/dl/")
                logger.info(f"📸 {nama}: {link}")
                return
        except Exception:
            pass
        # coba 2: 0x0.st
        try:
            r = _rq.post(
                "https://0x0.st",
                files={"file": (f"{nama}.png", data, "image/png")},
                headers={"User-Agent": "Mozilla/5.0 bot-tiktok"},
                timeout=30,
            )
            if r.text.strip().startswith("http"):
                logger.info(f"📸 {nama}: {r.text.strip()}")
                return
        except Exception:
            pass
        # coba 3: commit langsung ke repo GitHub (pasti jalan, hosting bisa akses GitHub)
        token = os.getenv("GITHUB_TOKEN", "")
        if token:
            path = f"debug/{nama}.png"
            r = _rq.put(
                f"https://api.github.com/repos/project456-source/project456/contents/{path}",
                headers={"Authorization": f"Bearer {token}",
                         "Accept": "application/vnd.github+json"},
                json={"message": f"debug screenshot {nama}",
                      "content": _b64.b64encode(data).decode(),
                      "branch": "main"},
                timeout=30,
            )
            if r.status_code in (200, 201):
                logger.info(f"📸 {nama}: https://github.com/project456-source/project456/blob/main/{path}")
                return
            logger.warning(f"📸 GitHub upload gagal ({r.status_code}): {r.text[:200]}")
        else:
            logger.warning("📸 semua host gagal dan GITHUB_TOKEN nggak di-set")
    except Exception as e:
        logger.warning(f"📸 {nama} gagal total: {e}")

from curl_cffi import requests as cf_requests
from playwright.async_api import async_playwright

logger = logging.getLogger('TikTokBot')

SEARCH_URL = "https://tiktok.com/search?q={q}"
VIDEO_RE = re.compile(r'/(@[\w.\-]+)/video/(\d{15,22})')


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
        self.username = os.getenv("TIKTOK_USERNAME", "bocahgaming336")
        self.last_error_captcha = False

    # ---------- session ----------

    def load_cookies(self):
        if not os.path.exists(self.cookies_path):
            logger.warning("⚠️ cookies.json belum ada — harus login manual sekali")
            return False
        try:
            with open(self.cookies_path, encoding='utf-8') as f:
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
            if cookies:
                with open(self.cookies_path, 'w', encoding='utf-8') as f:
                    json.dump(cookies, f, indent=2)
                logger.info(f"💾 Session disimpan ({len(cookies)} cookies)")
        except OSError as e:
            logger.error(f"Gagal save session: {e}")

    def keepalive_ping(self):
        """Ping ringan via curl_cffi DENGAN cookies sesi agar session tetap aktif."""
        cookie_dict = {}
        if os.path.exists(self.cookies_path):
            try:
                with open(self.cookies_path, encoding='utf-8') as f:
                    raw_cookies = json.load(f)
                for c in raw_cookies:
                    if 'tiktok.com' in c.get('domain', ''):
                        cookie_dict[c['name']] = c['value']
            except Exception as e:
                logger.warning(f"Gagal baca cookies untuk keepalive: {e}")

        try:
            r = cf_requests.get(
                "https://tiktok.com",
                cookies=cookie_dict,
                impersonate="chrome",
                timeout=15,
            )
            logger.info(f"📡 Keep-alive ping (dengan cookies): HTTP {r.status_code}")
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
            viewport={"width": 1920, "height": 1080},
            user_agent=(
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/131.0.0.0 Safari/537.36'
            ),
            locale='id-ID',
            timezone_id='Asia/Jakarta',
            args=[
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-gpu',
                '--memory-pressure-off',
                '--disable-blink-features=AutomationControlled',
            ],
        )

        # Sembunyikan jejak webdriver agar halaman /search tidak disembunyikan TikTok
        await self.context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )

        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()

        # Inject cookies hanya jika browser_profile belum memiliki sessionid aktif
        existing_cookies = await self.context.cookies("https://tiktok.com")
        has_active_session = any(c.get('name') == 'sessionid' for c in existing_cookies)

        if not has_active_session and os.path.exists(self.cookies_path):
            try:
                with open(self.cookies_path, encoding='utf-8') as f:
                    cookies = json.load(f)
                if cookies:
                    await self.context.add_cookies(cookies)
                    logger.info(f"🍪 {len(cookies)} cookies awal diinject ke browser")
            except (json.JSONDecodeError, OSError) as e:
                logger.error(f"Gagal inject cookies: {e}")
        elif has_active_session:
            logger.info("🔑 Menggunakan sesi aktif dari browser_profile")

    async def stop(self):
        await self.save_session()
        try:
            if self.context:
                await self.context.close()
            if self.playwright:
                await self.playwright.stop()
        except Exception as e:
            logger.warning(f"Stop browser: {e}")
        self.context = None
        self.page = None
        self.playwright = None

    # ---------- aksi ----------

    async def search_videos(self, keyword, max_videos=10):
        """Buka halaman search, tangkap API search JSON + fallback DOM link."""
        encoded_q = urllib.parse.quote(keyword)
        url = SEARCH_URL.format(q=encoded_q)
        hrefs = []
        raw_logs = []

        async def handle_response(resp):
            if any(k in resp.url for k in ['/api/search/', '/api/recommend/', 'item_list']):
                try:
                    if resp.status != 200:
                        return
                    data = await resp.json()
                    raw_logs.append(f"{resp.url[:120]} -> 200 OK")

                    items = data.get('data') or data.get('item_list') or []
                    for entry in items:
                        if not isinstance(entry, dict):
                            continue
                        item = entry.get('item', entry)
                        if not isinstance(item, dict):
                            continue
                        vid = str(item.get('id', ''))
                        author = item.get('author', {}).get('uniqueId') if isinstance(item.get('author'), dict) else None

                        # Hanya simpan jika format @username dan ID video lengkap (15-22 digit)
                        if author and re.fullmatch(r'\d{15,22}', vid):
                            full = f"@{author}/video/{vid}"
                            if full not in hrefs:
                                hrefs.append(full)
                except Exception:
                    pass

        self.page.on('response', handle_response)
        try:
            await self.page.goto(url, wait_until='domcontentloaded', timeout=45000)
            await self.page.wait_for_timeout(3000)

            # Deteksi dini jika sesi kedaluwarsa atau kena captcha
            if "login" in self.page.url or await self.page.locator('#captcha-verify-container-main-page').count() > 0:
                logger.warning("⚠️ Halaman search tertahan Login / Captcha! Perbarui cookies.json")

            for _ in range(8):
                # Fallback DOM: ambil semua elemen <a href="/@user/video/123..."> yang sudah ter-render
                dom_links = await self.page.evaluate('''() => {
                    return Array.from(document.querySelectorAll('a[href*="/video/"]'))
                        .map(a => a.getAttribute('href'));
                }''')
                for link in dom_links:
                    m = VIDEO_RE.search(link or '')
                    if m:
                        full = f"{m.group(1)}/video/{m.group(2)}"
                        if full not in hrefs:
                            hrefs.append(full)

                if len(hrefs) >= max_videos:
                    break

                await self.page.mouse.wheel(0, random.randint(900, 1600))
                await self.page.wait_for_timeout(2000)

            tag = re.sub(r'[^\w\-]', '_', keyword)
            if not hrefs:
                await self.page.screenshot(path=f"debug_search_{tag}.png")
                with open(f"debug_search_{tag}.txt", "w", encoding='utf-8') as f:
                    f.write(f"URL akhir: {self.page.url}\n")
                    f.write(f"API ketangkep: {raw_logs}\n")
                logger.error(
                    f"🔍 '{keyword}': 0 video — cek debug_search_{tag}.png & .txt"
                )
            else:
                logger.info(f"🔍 '{keyword}': ketemu {len(hrefs)} video valid")
        except Exception as e:
            logger.error(f"Search '{keyword}' gagal: {e}")
        finally:
            try:
                self.page.remove_listener('response', handle_response)
            except Exception:
                pass
        return hrefs[:max_videos]

    async def open_video(self, video_path):
        """Buka halaman video menggunakan path '@user/video/ID'."""
        if video_path.startswith('http'):
            base = video_path
        elif video_path.startswith('/'):
            base = f"https://www.tiktok.com{video_path}"
        elif video_path.startswith('@'):
            base = f"https://www.tiktok.com/{video_path}"
        else:
            base = f"https://tiktok.com{video_path}"

        # Paksa render halaman video penuh (bukan overlay di atas feed)
        sep = '&' if '?' in base else '?'
        url = f"{base}{sep}is_from_webapp=1&sender_device=pc"

        await self.page.goto(url, wait_until='domcontentloaded', timeout=45000)
        await self.page.wait_for_timeout(random.randint(2000, 3500))
        final = self.page.url
        if '/404' in final:
            logger.warning(f"❌ 404 beneran: dibuka {url} → mendarat di {final}")
            return False
        logger.info(f"✅ Buka video OK: {final}")
        return True
        
    async def watch_and_scroll(self):
        """Nonton dulu bentar + scroll — perilaku manusia sebelum komen."""
        await self.page.wait_for_timeout(random.randint(3500, 7500))
        await self.page.mouse.wheel(0, random.randint(300, 700))
        await self.page.wait_for_timeout(random.randint(1500, 3000))

    async def post_comment(self, video_id, text):
        """Komen lewat kolom input asli, dengan fallback klik berlapis anti overlay/inert.
        v11: debug screenshot ke catbox + verifikasi pakai teks komentar (bukan username)."""
        safe_name = re.sub(r'[^\w.-]', '_', video_id)
        self.last_error_captcha = False
        try:
            # 0) Log halaman yang beneran di-load — mastiin bukan redirect login
            logger.info(f"🔎 Halaman sekarang: {self.page.url} | title: {await self.page.title()}")
            await kirim_screenshot(self.page, f"1buka_{safe_name}")

            # 0b) Deteksi captcha challenge — kalau akun lagi di-challenge, jangan submit
            try:
                captcha_el = self.page.locator(
                    '[class*="captcha"], [id*="captcha"], [class*="verify-bar"], '
                    '[class*="slide"], [data-e2e="captcha"]'
                )
                if await captcha_el.count() > 0:
                    logger.warning("🧩 Captcha muncul di halaman video — skip video ini, akun lagi di-challenge")
                    await kirim_screenshot(self.page, f"0captcha_{safe_name}")
                    self.last_error_captcha = True
                    return False
            except Exception:
                pass

            # Cek cepat apakah pembuat video mematikan kolom komentar
            disabled_notice = self.page.locator(
                'text=/Comments are turned off|Komentar dinonaktifkan|komentar dimatikan/i'
            ).first
            if await disabled_notice.count() > 0:
                logger.info(f"⏭️ Skip video {video_id}: kolom komentar dinonaktifkan pembuat video")
                return False

            # 1) Buka panel komentar: klik nyata dulu, force, baru dispatch
            for attempt in range(3):
                if await self.page.locator('[data-e2e="comment-input"]').count() > 0:
                    break
                icons = self.page.locator('[data-e2e="comment-icon"]')
                for i in range(await icons.count()):
                    icon = icons.nth(i)
                    try:
                        await icon.scroll_into_view_if_needed(timeout=2000)
                        await icon.click(timeout=4000, force=True)
                        logger.info(f"🖱️ Ikon komentar diklik (force, index {i}, percobaan {attempt + 1})")
                        break
                    except Exception:
                        try:
                            await icon.dispatch_event("click")
                            logger.info(f"🖱️ Ikon komentar dispatch (index {i})")
                        except Exception:
                            pass
                await self.page.wait_for_timeout(random.randint(1500, 2500))

            # 2) Tunggu input benar-benar visible (panel render penuh)
            box = self.page.locator(
                'div[contenteditable="true"][data-e2e="comment-input"], '
                'div[contenteditable="true"][data-e2e="comment-input-box"], '
                'div[contenteditable="true"][role="textbox"], '
                'div[contenteditable="true"][data-placeholder], '
                'div[contenteditable="true"]'
            ).first
            try:
                await box.wait_for(state="visible", timeout=12000)
            except Exception:
                if await disabled_notice.count() > 0:
                    logger.info(f"⏭️ Skip video {video_id}: kolom komentar dinonaktifkan")
                    return False
                try:
                    vals = await self.page.locator('[data-e2e]').evaluate_all(
                        "els => [...new Set(els.map(e => e.getAttribute('data-e2e')))]"
                    )
                    logger.info(f"🏷️ data-e2e di halaman: {vals}")
                    logger.info(f"🔐 Login button: {await self.page.locator('[data-e2e=\"browse-login-button\"]').count()}")
                    logger.info(f"📄 Judul: {await self.page.title()}")
                except Exception as e:
                    logger.info(f"Debug log gagal: {e}")
                await kirim_screenshot(self.page, f"2panel_gagal_{safe_name}")
                logger.error(
                    f"Komen di {video_id} gagal: comment input nggak muncul "
                    f"(URL sekarang: {self.page.url})"
                )
                return False

            # Screenshot panel yang udah kebuka
            await kirim_screenshot(self.page, f"2panel_{safe_name}")

            # 3) Fokuskan input: click normal -> force -> dispatch focus
            focused = False
            try:
                await box.click(timeout=5000)
                focused = True
            except Exception:
                try:
                    await box.click(timeout=3000, force=True)
                    focused = True
                    logger.info("🖱️ Input komentar diklik (force)")
                except Exception:
                    try:
                        await box.dispatch_event("focus")
                        focused = True
                        logger.info("🖱️ Input komentar di-focus via JS")
                    except Exception as e:
                        logger.warning(f"Semua cara fokus input gagal: {e}")
            await self.page.wait_for_timeout(random.randint(500, 900))

            # 4) Ketik: keyboard.type kalau fokus berhasil, press_sequentially kalau nggak
            if focused:
                await self.page.keyboard.type(text, delay=random.randint(40, 100))
            else:
                await box.press_sequentially(text, delay=random.randint(40, 100))
            await self.page.wait_for_timeout(random.randint(600, 1200))

            # 5) Kirim: click normal -> force -> dispatch
            sent = False
            btn = self.page.locator(
                'button[data-e2e="comment-post-button"], '
                'div[data-e2e="comment-post-button"], '
                'button[data-e2e="post-button"], '
                '[data-e2e="comment-post-button"]'
            ).first
            try:
                await btn.click(timeout=4000)
                sent = True
            except Exception:
                try:
                    await btn.click(timeout=3000, force=True)
                    sent = True
                    logger.info("🖱️ Tombol kirim diklik (force)")
                except Exception:
                    try:
                        await btn.dispatch_event("click")
                        sent = True
                        logger.info("🖱️ Tombol kirim di-dispatch via JS")
                    except Exception:
                        pass
            if not sent:
                # Fallback final: tekan Enter di kolom input (kirim komentar)
                await box.click(timeout=3000, force=True)
                await self.page.keyboard.press("Enter")
                logger.info("⌨️ Komen dikirim via Enter")
            # Cek captcha SETELAH submit — challenge sering baru muncul pas kirim
            try:
                captcha_after = self.page.locator(
                    '[class*="captcha"], [id*="captcha"], [class*="verify-bar"], '
                    '[class*="slide"], [data-e2e="captcha"]'
                )
                if await captcha_after.count() > 0:
                    logger.warning("🧩 Captcha muncul SETELAH submit — komentar ditahan, tandai challenge")
                    await kirim_screenshot(self.page, f"0captcha_submit_{safe_name}")
                    self.last_error_captcha = True
                    return False
            except Exception:
                pass
            await self.page.wait_for_timeout(random.randint(1500, 2500))

            # Screenshot setelah submit — komentar harusnya udah nongkrong di panel
            await kirim_screenshot(self.page, f"3submit_{safe_name}")

            # 6) Verifikasi JUJUR: reload, buka panel lagi, cari TEKS komentar.
            #    JANGAN cari self.username — bot login sebagai username itu, jadi
            #    namanya muncul di kotak input/avatar/panel mana-mana (selalu "ketemu").
            await self.page.reload(wait_until='domcontentloaded', timeout=45000)
            await self.page.wait_for_timeout(random.randint(2500, 4000))
            for attempt in range(3):
                icons = self.page.locator('[data-e2e="comment-icon"]')
                for i in range(await icons.count()):
                    try:
                        await icons.nth(i).click(timeout=3000, force=True)
                        break
                    except Exception:
                        pass
                await self.page.wait_for_timeout(2000)
                body = await self.page.content()
                if text[:30] in body:
                    logger.info(f"✅✅ Komentar TERLIHAT di panel — teks komentar ketemu, pasti nempel")
                    return True
                try:
                    await self.page.mouse.wheel(0, 3000)
                except Exception:
                    pass
                await self.page.wait_for_timeout(1500)

            # Gagal: log isi panel buat liat pesan error TikTok
            logger.warning(f"⚠️ Komentar NGGAK ketemu setelah reload — post gagal atau shadow-hide")
            try:
                panel = self.page.locator('[data-e2e="comment-list"], [data-e2e="comment-input-box"]').first
                logger.warning(f"🔎 Isi panel: {(await panel.inner_text())[:400]}")
            except Exception:
                pass
            await kirim_screenshot(self.page, f"4verif_{safe_name}")
            return False
        except Exception as e:
            logger.error(f"Komen di {video_id} gagal: {e}")
            return False
