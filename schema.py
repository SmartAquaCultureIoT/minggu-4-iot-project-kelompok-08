"""Pembingkaian baris, validasi skema telemetri, dan konversi ke Protobuf."""
import json
import math

import telemetry_pb2

MAX_LINE_BYTES = 512

# nama field: (tipe, minimum, maksimum) atau (str, panjang minimum, panjang maksimum)
SCHEMA = {
    "node_id": (str, 1, 64),
    "timestamp": (int, 0, 2**63 - 1),
    "seq": (int, 0, 2**32 - 1),
    "temp": (float, -40.0, 125.0),
    "hum": (float, 0.0, 100.0),
    "lux": (int, 0, 200_000),
    "battery": (float, 0.0, 5.0),
    "status": (str, 1, 32),
}


class TelemetryError(ValueError):
    """Frame tidak dapat dipakai (framing, encoding, JSON, atau skema)."""


class LineFramer:
    """Memotong aliran byte menjadi frame berpembatas newline.

    Frame yang lebih panjang dari max_len dibuang sampai newline berikutnya.
    """

    def __init__(self, max_len=MAX_LINE_BYTES):
        self.max_len = max_len
        self.errors = 0
        self._buf = bytearray()
        self._discarding = False

    def feed(self, chunk):
        frames = []
        parts = chunk.split(b"\n")
        for i, part in enumerate(parts):
            if not self._discarding:
                self._buf += part
                if len(self._buf) > self.max_len:
                    self.errors += 1
                    self._buf.clear()
                    self._discarding = True
            if i < len(parts) - 1:  # bertemu newline: frame selesai
                if not self._discarding:
                    line = bytes(self._buf).strip()
                    if line:
                        frames.append(line)
                self._buf.clear()
                self._discarding = False
        return frames


def parse_frame(line):
    """Ubah satu frame byte menjadi dict yang lolos validasi skema."""
    try:
        data = json.loads(line.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise TelemetryError(f"bukan UTF-8: {exc.reason}") from exc
    except (json.JSONDecodeError, RecursionError) as exc:
        raise TelemetryError("JSON rusak atau terpotong") from exc
    return validate(data)


def validate(data):
    if not isinstance(data, dict):
        raise TelemetryError("payload harus objek JSON")
    clean = {}
    for name, (kind, low, high) in SCHEMA.items():
        if name not in data:
            raise TelemetryError(f"field '{name}' tidak ada")
        value = data[name]
        if kind is str:
            if not isinstance(value, str) or not low <= len(value) <= high:
                raise TelemetryError(f"field '{name}' harus teks {low}-{high} karakter")
            try:
                value.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise TelemetryError(f"field '{name}' berisi karakter tidak valid") from exc
        else:
            allowed = (int,) if kind is int else (int, float)
            if isinstance(value, bool) or not isinstance(value, allowed):
                raise TelemetryError(f"field '{name}' harus {kind.__name__}")
            if (isinstance(value, float) and not math.isfinite(value)) or not low <= value <= high:
                raise TelemetryError(f"field '{name}' di luar rentang {low}..{high}")
            value = kind(value)
        clean[name] = value
    return clean


def to_protobuf(data):
    return telemetry_pb2.TelemetryPacket(**data).SerializeToString()
