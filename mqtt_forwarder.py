"""Pengirim antrean SQLite ke broker MQTT pada thread terpisah."""
import logging
import threading

import paho.mqtt.client as mqtt
from google.protobuf.message import DecodeError

import telemetry_pb2

log = logging.getLogger("mqtt")


class MqttForwarder:
    def __init__(self, queue, host, port, topic_template):
        self.queue = queue
        self.host, self.port = host, port
        self.topic_template = topic_template
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect

    def start(self):
        # connect_async + loop_start: paho mencoba ulang sendiri bila broker mati
        self.client.connect_async(self.host, self.port, keepalive=15)
        self.client.loop_start()
        self._thread.start()
        log.info("Menghubungi broker %s:%s (data diantrekan selama offline)", self.host, self.port)

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=8)
        self.client.disconnect()
        self.client.loop_stop()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.warning("Broker menolak koneksi: %s", reason_code)
        else:
            log.info("Broker terhubung, antrean tertunda: %d", self.queue.pending())

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        if not self._stop.is_set():
            log.warning("Broker terputus (%s), data disimpan ke SQLite", reason_code)

    def _send(self, payload):
        if self._stop.is_set() or not self.client.is_connected():
            return False
        packet = telemetry_pb2.TelemetryPacket()
        try:
            packet.ParseFromString(payload)
        except DecodeError:
            log.error("Baris antrean rusak, dibuang")
            return True
        # Karakter khusus topik MQTT diganti agar node_id tidak merusak topik
        node = packet.node_id.translate(str.maketrans("/+#\0", "____"))
        try:
            info = self.client.publish(self.topic_template.format(node_id=node), payload, qos=1)
            info.wait_for_publish(timeout=5)
            return info.is_published()
        except (RuntimeError, ValueError) as exc:
            log.warning("Publikasi gagal: %s", exc)
            return False

    def _run(self):
        while not self._stop.is_set():
            sent = 0
            if self.client.is_connected():
                try:
                    sent = self.queue.flush(self._send)
                except Exception:  # thread pengirim tidak boleh mati
                    log.exception("Gagal memproses antrean")
                if sent > 1:
                    log.info("%d data antrean terkirim (FIFO), sisa %d", sent, self.queue.pending())
            if not sent:
                self._stop.wait(0.5)
