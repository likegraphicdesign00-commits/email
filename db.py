import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple


class CampaignDB:
    def __init__(self, db_path: str = "campanas.db"):
        self.db_path = Path(db_path)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    error TEXT DEFAULT '',
                    sent_at TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def add_emails(self, emails: List[str]) -> Tuple[int, int]:
        """Agrega correos únicos a la cola. Retorna (agregados, ya_existentes)."""
        now = datetime.now().isoformat(timespec="seconds")
        added = 0
        skipped = 0
        with self._connect() as conn:
            for email in emails:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO queue (email, status, created_at) VALUES (?, 'pending', ?)",
                    (email, now),
                )
                if cur.rowcount > 0:
                    added += 1
                else:
                    skipped += 1
            conn.commit()
        return added, skipped

    def get_stats(self) -> Dict[str, int]:
        stats = {"pending": 0, "sent": 0, "failed": 0, "total": 0}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM queue GROUP BY status"
            ).fetchall()
            for row in rows:
                stats[row["status"]] = row["cnt"]
                stats["total"] += row["cnt"]
        return stats

    def get_next_pending(self) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT email FROM queue WHERE status = 'pending' ORDER BY email ASC LIMIT 1"
            ).fetchone()
            return row["email"] if row else None

    def mark_sent(self, email: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                "UPDATE queue SET status = 'sent', error = '', sent_at = ? WHERE email = ?",
                (now, email),
            )
            conn.commit()

    def mark_failed(self, email: str, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE queue SET status = 'failed', error = ? WHERE email = ?",
                (error[:500], email),
            )
            conn.commit()

    def requeue_failed(self) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE queue SET status = 'pending', error = '' WHERE status = 'failed'"
            )
            conn.commit()
            return cur.rowcount

    def reset_all_to_pending(self) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE queue SET status = 'pending', error = '', sent_at = ''"
            )
            conn.commit()
            return cur.rowcount

    def clear_queue(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM queue")
            conn.commit()
