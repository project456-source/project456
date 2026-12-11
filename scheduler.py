import asyncio
import logging
from datetime import datetime, timedelta, timezone

from config import CONFIG

logger = logging.getLogger('TikTokBot')
WIB = timezone(timedelta(hours=7))

DEFAULT_WINDOWS = "00:30-05:00,11:30-13:00,18:30-20:00,21:30-23:30"


def parse_windows(raw):
    windows = []
    for part in raw.split(','):
        part = part.strip()
        if not part or '-' not in part:
            continue
        start_s, end_s = part.split('-', 1)
        try:
            sh, sm = map(int, start_s.split(':'))
            eh, em = map(int, end_s.split(':'))
        except ValueError:
            logger.warning(f"Window rusak diabaikan: {part}")
            continue
        windows.append((sh * 60 + sm, eh * 60 + em))
    return windows


class BotScheduler:
    def __init__(self):
        self.windows = CONFIG.windows_parsed()
        if not self.windows:
            self.windows = parse_windows(DEFAULT_WINDOWS)
        logger.info(f"📅 Window aktif (WIB): {[f'{s//60:02d}:{s%60:02d}-{e//60:02d}:{e%60:02d}' for s, e in self.windows]}")

    def is_active_now(self):
        now = datetime.now(WIB)
        cur = now.hour * 60 + now.minute
        return any((s <= cur < e) if s < e else (cur >= s or cur < e)
                   for s, e in self.windows)

    async def wait_until_next_window(self):
        if self.is_active_now():
            return datetime.now(WIB)
        """Tidur sampai window berikutnya mulai. Return datetime mulai (WIB)."""
        while True:
            now = datetime.now(WIB)
            cur = now.hour * 60 + now.minute
            starts = sorted(s for s, _ in self.windows)
            nxt = next((s for s in starts if s > cur), starts[0])
            delta_min = nxt - cur
            if delta_min <= 0:
                delta_min += 24 * 60
            target = now + timedelta(minutes=delta_min)
            logger.info(f"😴 Di luar window. Tidur {delta_min} menit → bangun {target.strftime('%H:%M')} WIB")
            await asyncio.sleep(delta_min * 60)
            return target

    def seconds_left_in_window(self):
        now = datetime.now(WIB)
        cur = now.hour * 60 + now.minute
        for s, e in self.windows:
            if s < e:
                if s <= cur < e:
                    return (e - cur) * 60
            elif cur >= s or cur < e:
                return ((e + 1440 - cur) if cur >= s else (e - cur)) * 60
        return 0
