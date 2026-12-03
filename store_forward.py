"""C6: Offline Store-and-Forward berbasis SQLite (FIFO, at-least-once)."""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path


class StoreForward:
    def __init__(self, db_path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        with self._db:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS pending_telemetry (
                       id            INTEGER PRIMARY KEY AUTOINCREMENT,
                       payload_proto BLOB NOT NULL,
                       created_at    TEXT NOT NULL
                   )"""
            )

    def store(self, payload_proto):
        """Simpan dulu ke disk, baru dikirim (tahan terhadap mati mendadak)."""
        created = datetime.now().astimezone().isoformat(timespec="milliseconds")
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO pending_telemetry (payload_proto, created_at) VALUES (?, ?)",
                (payload_proto, created),
            )

    def pending(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM pending_telemetry").fetchone()[0]

    def flush(self, send, limit=100):
        """Kirim antrean secara FIFO.

        send(payload) harus mengembalikan True hanya jika broker sudah
        mengonfirmasi. Baris dihapus setelah konfirmasi; pada kegagalan pertama
        proses berhenti agar urutan tetap terjaga.
        """
        with self._lock:
            rows = self._db.execute(
                "SELECT id, payload_proto FROM pending_telemetry ORDER BY id LIMIT ?", (limit,)
            ).fetchall()
        sent = 0
        for row_id, payload in rows:
            if not send(bytes(payload)):
                break
            with self._lock, self._db:
                self._db.execute("DELETE FROM pending_telemetry WHERE id = ?", (row_id,))
            sent += 1
        return sent

    def close(self):
        with self._lock:
            self._db.close()
