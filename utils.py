import asyncio
import logging
import os
import random

logger = logging.getLogger('TikTokBot')


def load_variants():
    raw = os.getenv('COMMENT_VARIANTS', '')
    variants = [v.strip() for v in raw.split('|') if v.strip()]
    if not variants:
        raise ValueError("COMMENT_VARIANTS kosong di .env")
    return variants


def pick_variant(variants, last_index=None):
    """Rotasi varian: jangan pernah dua kali berurutan kalau bisa."""
    if len(variants) == 1:
        return 0, variants[0]
    choices = [i for i in range(len(variants)) if i != last_index]
    idx = random.choice(choices)
    return idx, variants[idx]


async def human_delay(min_s, max_s):
    """Jeda acak + jitter kecil biar nggak kayak robot metronom."""
    base = random.uniform(min_s, max_s)
    jitter = random.uniform(0, base * 0.15)
    await asyncio.sleep(base + jitter)


async def human_scroll(page, times=None):
    """Scroll kayak manusia: pelan, berhenti random, kadang ke atas dikit."""
    times = times or random.randint(2, 5)
    for _ in range(times):
        amount = random.randint(250, 600)
        await page.mouse.wheel(0, amount)
        await asyncio.sleep(random.uniform(0.8, 2.2))
        if random.random() < 0.15:  # kadang scroll balik dikit
            await page.mouse.wheel(0, -random.randint(80, 200))
            await asyncio.sleep(random.uniform(0.5, 1.2))


def validate_config():
    missing = []
    for key in ('KEYWORDS', 'COMMENT_VARIANTS', 'DAILY_LIMIT'):
        if not os.getenv(key):
            missing.append(key)
    if missing:
        raise ValueError(f"Config .env kurang: {', '.join(missing)}")
    logger.info("✅ Config valid")
