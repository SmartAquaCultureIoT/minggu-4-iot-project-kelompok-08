"""Edge Gateway: serial -> validasi JSON -> arsip CBOR -> antrean SQLite -> MQTT.

Konfigurasi lewat variabel lingkungan (lihat README) atau argumen --port.
SERIAL_PORT dapat berupa:
  /tmp/ttyIoT               port virtual dari simulated_sender.py (bawaan)
  /dev/cu.usbserial-0001    ESP32 di macOS
  /dev/ttyUSB0              ESP32 di Linux
  socket://host:7000        aliran serial lewat TCP (dipakai di Docker)
  auto                      pilih port USB serial pertama yang ditemukan
"""
import argparse
import glob
import logging
import os
import signal
import threading
from pathlib import Path

import serial

from cbor_archive import CborArchive
from mqtt_forwarder import MqttForwarder
from schema import LineFramer, TelemetryError, parse_frame, to_protobuf
from store_forward import StoreForward

log = logging.getLogger("gateway")

AUTO_PATTERNS = (
    "/dev/cu.usbserial*", "/dev/cu.SLAB_USBtoUART*", "/dev/cu.wchusbserial*",
    "/dev/cu.usbmodem*", "/dev/ttyUSB*", "/dev/ttyACM*",
)


def resolve_port(port):
    if port != "auto":
        return port
    for pattern in AUTO_PATTERNS:
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches[0]
    raise serial.SerialException("tidak ada perangkat USB serial yang terdeteksi")


class Gateway:
    def __init__(self, port, baudrate, archive, queue, stop,
                 retry_min=1.0, retry_max=5.0, idle_warn=10.0):
        self.port, self.baudrate = port, baudrate
        self.archive, self.queue, self.stop = archive, queue, stop
        self.retry_min, self.retry_max, self.idle_warn = retry_min, retry_max, idle_warn
        self.ok = 0
        self.rejected = 0

    def handle_frame(self, frame):
        try:
            data = parse_frame(frame)
        except TelemetryError as exc:
            self.rejected += 1
            log.warning("Frame ditolak (%s): %r", exc, frame[:80])
            return False
        proto = to_protobuf(data)
        # Disk penuh / izin salah dicatat, tetapi tidak menghentikan ingestion
        cbor_len = 0
        try:
            cbor_len = self.archive.append(data)
        except OSError as exc:
            log.error("Gagal menulis arsip CBOR: %s", exc)
        try:
            self.queue.store(proto)
        except Exception:
            log.exception("Gagal menyimpan ke antrean SQLite")
        self.ok += 1
        log.info("OK #%d %s seq=%d temp=%.2f hum=%.1f | JSON %dB CBOR %dB PB %dB",
                 self.ok, data["node_id"], data["seq"], data["temp"], data["hum"],
                 len(frame), cbor_len, len(proto))
        return True

    def read_stream(self, link):
        framer = LineFramer()
        idle = 0.0
        while not self.stop.is_set():
            # tunggu 1 byte (maks. timeout 1 s), lalu ambil sisanya yang sudah tiba
            chunk = link.read(1)
            if chunk:
                waiting = link.in_waiting
                if waiting:
                    chunk += link.read(waiting)
                idle = 0.0
            else:
                idle += link.timeout
                if idle >= self.idle_warn:
                    log.warning("Tidak ada data selama %.0f detik", idle)
                    idle = 0.0
            before = framer.errors
            for frame in framer.feed(chunk):
                self.handle_frame(frame)
            if framer.errors > before:
                self.rejected += framer.errors - before
                log.warning("Framing error: frame melebihi %d byte, dibuang", framer.max_len)

    def run(self):
        """Pemulihan otomatis dengan jeda bertingkat (exponential backoff)."""
        delay = self.retry_min
        while not self.stop.is_set():
            try:
                port = resolve_port(self.port)
                with serial.serial_for_url(port, baudrate=self.baudrate, timeout=1.0) as link:
                    log.info("Serial terhubung: %s @ %d baud", port, self.baudrate)
                    delay = self.retry_min
                    self.read_stream(link)
            except (serial.SerialException, OSError) as exc:
                if self.stop.is_set():
                    break
                log.warning("Serial bermasalah: %s. Coba lagi dalam %.0f detik", exc, delay)
                self.stop.wait(delay)
                delay = min(delay * 2, self.retry_max)
        log.info("Berhenti. Frame valid: %d, ditolak: %d", self.ok, self.rejected)


def main():
    env = os.environ.get
    parser = argparse.ArgumentParser(description="IoT Edge Gateway Lab-3")
    parser.add_argument("--port", default=env("SERIAL_PORT", "/tmp/ttyIoT"))
    parser.add_argument("--baudrate", type=int, default=int(env("BAUDRATE", "115200")))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, datefmt="%H:%M:%S",
                        format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s")

    data_dir = Path(env("DATA_DIR", str(Path(__file__).resolve().parent / "data")))
    archive = CborArchive(data_dir / "telemetry_archive.cbor",
                          int(env("ARCHIVE_MAX_BYTES", "10240")),
                          int(env("ARCHIVE_BACKUPS", "5")))
    queue = StoreForward(data_dir / "gateway.db")

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    forwarder = None
    mqtt_host = env("MQTT_HOST", "localhost")
    if mqtt_host:
        forwarder = MqttForwarder(queue, mqtt_host, int(env("MQTT_PORT", "1883")),
                                  env("MQTT_TOPIC", "iot/lab03/{node_id}/telemetry"))
        forwarder.start()
    try:
        Gateway(args.port, args.baudrate, archive, queue, stop).run()
    finally:
        if forwarder:
            forwarder.stop()
        log.info("Data tertunda di SQLite: %d", queue.pending())
        queue.close()


if __name__ == "__main__":
    main()
