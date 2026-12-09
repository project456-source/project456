import logging
import os
import sqlite3
from datetime import datetime, timedelta, timezone

logger = logging.getLogger('TikTokBot')
WIB = timezone(timedelta(hours=7))


def today_wib():
    return datetime.now(WIB).strftime('%Y-%m-%d')


class Database:
    def __init__(self, db_path=None):
        base = os.path.dirname(os.path.abspath(__file__))
        self.db_path = db_path or os.path.join(base, 'bot_data.db')
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS comments (
                video_id TEXT PRIMARY KEY,
                keyword TEXT,
                comment_text TEXT,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS daily_stats (
                day TEXT PRIMARY KEY,
                count INTEGER DEFAULT 0
            );
        """)
        self.conn.commit()

    def has_commented(self, video_id):
        row = self.conn.execute(
            "SELECT 1 FROM comments WHERE video_id = ?", (video_id,)
        ).fetchone()
        return row is not None

    def add_comment(self, video_id, keyword, comment_text):
        try:
            self.conn.execute(
                "INSERT INTO comments (video_id, keyword, comment_text, created_at) VALUES (?,?,?,?)",
                (video_id, keyword, comment_text, datetime.now(WIB).isoformat())
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False  # udah pernah, bukan crash

    def get_today_count(self):
        row = self.conn.execute(
            "SELECT count FROM daily_stats WHERE day = ?", (today_wib(),)
        ).fetchone()
        return row[0] if row else 0

    def bump_today_count(self, n=1):
        day = today_wib()
        self.conn.execute(
            "INSERT INTO daily_stats (day, count) VALUES (?,?) "
            "ON CONFLICT(day) DO UPDATE SET count = count + ?",
            (day, n, n)
        )
        self.conn.commit()

    def close(self):
        self.conn.close()
