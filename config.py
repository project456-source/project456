# config.py — Pusat pengaturan bot project456
# Baca .env, validasi, dan sediakan CONFIG buat semua skrip lain.

import os
import logging
import sys
from dataclasses import dataclass, field
from typing import List

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger('Config')


# --- Helper konversi (HARUS di atas pemakaiannya) ---
def _int(value: str, default: int = 0) -> int:
    try:
        return int(str(value).strip()) if value and str(value).strip() else default
    except (ValueError, TypeError):
        return default

def _bool(value: str, default: bool = True) -> bool:
    if not value:
        return default
    return str(value).strip().lower() in ('true', '1', 'ya', 'yes', 'on')

def _list(value: str, sep: str = ',', default: List[str] = None) -> List[str]:
    """Pecah string jadi list. sep=',' buat keyword/hashtag, sep='|' buat varian komentar."""
    if not value or not value.strip():
        return default if default is not None else []
    return [item.strip() for item in value.split(sep) if item.strip()]


@dataclass
class BotConfig:
    """Semua settingan bot, ditarik dari .env."""

    # --- Auth & Session ---
    TIKTOK_USER: str = os.getenv('TIKTOK_USER', '')
    TIKTOK_PASS: str = os.getenv('TIKTOK_PASS', '')
    SESSION_FILE: str = os.getenv('SESSION_FILE', 'session/cookies.json')

    # --- Targeting ---
    KEYWORDS: List[str] = field(default_factory=lambda: _list(os.getenv('KEYWORDS', ''), sep=','))
    HASHTAGS: List[str] = field(default_factory=lambda: _list(os.getenv('HASHTAGS', ''), sep=','))
    FORBIDDEN_WORDS: List[str] = field(default_factory=lambda: _list(os.getenv('FORBIDDEN_WORDS', ''), sep=','))

    # --- Komentar ---
    # Dipisah pakai | (BUKAN koma) biar koma di dalam varian nggak kepotong
    COMMENT_VARIANTS: List[str] = field(default_factory=lambda: _list(os.getenv('COMMENT_VARIANTS', ''), sep='|'))

    # --- Limit & Timing (menit/detik sesuai nama) ---
    DAILY_LIMIT: int = field(default_factory=lambda: _int(os.getenv('DAILY_LIMIT', 25), 25))
    MAX_COMMENTS_PER_WINDOW: int = field(default_factory=lambda: _int(os.getenv('MAX_COMMENTS_PER_WINDOW', 6), 6))
    MIN_DELAY: int = field(default_factory=lambda: _int(os.getenv('MIN_DELAY', 120), 120))
    MAX_DELAY: int = field(default_factory=lambda: _int(os.getenv('MAX_DELAY', 300), 300))
    WATCH_SECONDS_MIN: int = field(default_factory=lambda: _int(os.getenv('WATCH_SECONDS_MIN', 4), 4))
    WATCH_SECONDS_MAX: int = field(default_factory=lambda: _int(os.getenv('WATCH_SECONDS_MAX', 9), 9))
    COOLDOWN_ON_FAIL: int = field(default_factory=lambda: _int(os.getenv('COOLDOWN_ON_FAIL', 2700), 2700))

    # --- Window jadwal aktif (WIB), format "HH:MM-HH:MM" dipisah koma ---
    ACTIVE_WINDOWS: List[str] = field(default_factory=lambda: _list(
        os.getenv('ACTIVE_WINDOWS', '00:30-05:00,11:30-13:00,18:30-20:00,21:30-23:30','23:00-23:59'), sep=','))

    # --- Path & File ---
    DB_PATH: str = os.getenv('DB_PATH', 'database/bot.db')
    LOG_FILE: str = os.getenv('LOG_FILE', 'bot_activity.log')
    HEADLESS: bool = field(default_factory=lambda: _bool(os.getenv('HEADLESS', 'true'), True))

    # --- Anti-deteksi ---
    RANDOM_USER_AGENT: bool = field(default_factory=lambda: _bool(os.getenv('RANDOM_USER_AGENT', 'true'), True))
    USE_PROXY: bool = field(default_factory=lambda: _bool(os.getenv('USE_PROXY', 'false'), False))
    PROXY_LIST: List[str] = field(default_factory=lambda: _list(os.getenv('PROXY_LIST', ''), sep=','))

    # --- Notifikasi (opsional, kosong = mati) ---
    NOTIFY_URL: str = os.getenv('NOTIFY_URL', '')

    def windows_parsed(self):
        """Ubah ACTIVE_WINDOWS jadi list tuple (start_mins, end_mins) dalam menit."""
        result = []
        for w in self.ACTIVE_WINDOWS:
            try:
                start, end = w.split('-')
                sh, sm = start.split(':')
                eh, em = end.split(':')
                result.append((int(sh) * 60 + int(sm), int(eh) * 60 + int(em)))
            except (ValueError, AttributeError):
                logger.warning(f"⚠️ Window jadwal format salah, dilewati: {w!r}")
        return result


# --- Singleton ---
CONFIG = BotConfig()


def validate_config() -> bool:
    """Cek config. Return True/False — TIDAK exit, biar main.py yang mutusin."""
    errors = []
    warnings = []

    if not CONFIG.COMMENT_VARIANTS:
        errors.append("COMMENT_VARIANTS kosong di .env")
    if not CONFIG.KEYWORDS and not CONFIG.HASHTAGS:
        errors.append("KEYWORDS dan HASHTAGS dua-duanya kosong — bot nggak tau mau nyari apa")
    if not CONFIG.SESSION_FILE or not os.path.exists(CONFIG.SESSION_FILE):
        warnings.append(f"Session file '{CONFIG.SESSION_FILE}' belum ada — login manual dulu buat export cookies")
    if CONFIG.MIN_DELAY >= CONFIG.MAX_DELAY:
        errors.append(f"MIN_DELAY ({CONFIG.MIN_DELAY}) harus lebih kecil dari MAX_DELAY ({CONFIG.MAX_DELAY})")
    if CONFIG.DAILY_LIMIT < 1:
        errors.append("DAILY_LIMIT harus minimal 1")
    if not CONFIG.windows_parsed():
        errors.append("ACTIVE_WINDOWS kosong atau semua formatnya salah")

    for w in warnings:
        logger.warning(f"⚠️ {w}")
    if errors:
        for e in errors:
            logger.error(f"❌ CONFIG: {e}")
        return False

    logger.info(
        f"✅ Config OK: {len(CONFIG.KEYWORDS)} keyword, {len(CONFIG.HASHTAGS)} hashtag, "
        f"{len(CONFIG.COMMENT_VARIANTS)} varian komentar, limit {CONFIG.DAILY_LIMIT}/hari, "
        f"{len(CONFIG.windows_parsed())} window aktif"
    )
    return True


# Validasi jalan saat import, TAPI nggak bunuhin proses —
# main.py yang manggil validate_config() dan mutusin restart atau nggak.
validate_config()
