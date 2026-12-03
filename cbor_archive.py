"""C3: arsip biner CBOR dengan rotasi berdasarkan ukuran file.

Isi file adalah CBOR Sequence (RFC 8742): rekaman CBOR yang disambung berurutan.
Tiap rekaman: {"received_at": <waktu lokal ISO 8601>, "payload": <byte CBOR>}
"""
import os
from datetime import datetime
from pathlib import Path

import cbor2


class CborArchive:
    def __init__(self, path, max_bytes=10_240, backups=5):
        self.path = Path(path)
        self.max_bytes = max_bytes
        self.backups = max(1, backups)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, data):
        payload = cbor2.dumps(data)  # (a) JSON -> CBOR
        record = cbor2.dumps({  # (b) byte CBOR + stempel waktu lokal
            "received_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "payload": payload,
        })
        size = self.path.stat().st_size if self.path.exists() else 0
        if size and size + len(record) > self.max_bytes:
            self._rotate()
        with self.path.open("ab") as f:
            f.write(record)
        return len(payload)

    def _rotate(self):
        # .4 -> .5, ... , file aktif -> .1 (cadangan tertua tertimpa)
        for i in range(self.backups - 1, 0, -1):
            src = self.path.with_name(f"{self.path.name}.{i}")
            if src.exists():
                os.replace(src, self.path.with_name(f"{self.path.name}.{i + 1}"))
        os.replace(self.path, self.path.with_name(f"{self.path.name}.1"))
