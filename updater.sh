#!/bin/bash
# updater.sh — jalan dari cron. Aman dipanggil berkali-kali.
set -u
cd "$(dirname "$0")"
LOG="updater.log"
NEEDS_RESTART=0
log() { echo "$(date '+%F %T') | $*" >> "$LOG"; }

log "=== CEK MULAI ==="

# ---------- 1. GIT PULL ----------
if [ -d .git ]; then
    git fetch origin main >> "$LOG" 2>&1
    LOCAL=$(git rev-parse HEAD)
    REMOTE=$(git rev-parse origin/main)
    if [ "$LOCAL" != "$REMOTE" ]; then
        git pull origin main >> "$LOG" 2>&1
        NEEDS_RESTART=1
        log "📦 Kode GitHub berubah → pull + restart"
    else
        log "Kode sama dengan GitHub"
    fi
else
    log "⚠️ Bukan repo git — lewati git pull"
fi

# ---------- 2. UPDATE LIBRARY (PyPI) ----------
for pkg in playwright curl_cffi python-dotenv; do
    LATEST=$(curl -s "https://pypi.org/pypi/$pkg/json" | python3 -c "import sys,json;print(json.load(sys.stdin)['info']['version'])" 2>/dev/null)
    CURRENT=$(pip3 show "$pkg" 2>/dev/null | awk '/^Version:/{print $2}')
    if [ -n "$LATEST" ] && [ "$LATEST" != "$CURRENT" ]; then
        log "⬆️ $pkg: $CURRENT → $LATEST"
        pip3 install -U "$pkg" >> "$LOG" 2>&1 && NEEDS_RESTART=1
        # kalau playwright ke-update, browser-nya harus ikut versi baru
        if [ "$pkg" = "playwright" ]; then
            python3 -m playwright install chromium >> "$LOG" 2>&1
        fi
    else
        log "$pkg sudah terbaru ($CURRENT)"
    fi
done

# ---------- 3. RESTART ----------
if [ "$NEEDS_RESTART" = "1" ]; then
    pm2 restart tiktok-bot >> "$LOG" 2>&1
    log "🔄 PM2 restart tiktok-bot"
else
    log "Tidak ada perubahan — tidak restart"
fi
log "=== CEK SELESAI ==="
Pasang cron di hosting (via panel/cron Wisbyte, atau `crontab -e`):
*/30 * * * * cd /home/container && bash updater.sh
