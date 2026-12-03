import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import telemetry_pb2  # noqa: E402
from baca_arsip import read_records  # noqa: E402
from cbor_archive import CborArchive  # noqa: E402
from gateway_service import Gateway  # noqa: E402
from schema import LineFramer, TelemetryError, parse_frame, to_protobuf  # noqa: E402
from simulated_sender import make_payload  # noqa: E402
from store_forward import StoreForward  # noqa: E402


def frame(**changes):
    data = make_payload(1)
    data.update(changes)
    return json.dumps(data).encode()


class TestFraming(unittest.TestCase):
    def test_split_chunks_and_crlf(self):
        f = LineFramer()
        self.assertEqual(f.feed(b'{"a":'), [])
        self.assertEqual(f.feed(b'1}\r\n{"b":2}\n{"c"'), [b'{"a":1}', b'{"b":2}'])

    def test_oversize_is_dropped_then_recovers(self):
        f = LineFramer(max_len=16)
        self.assertEqual(f.feed(b"x" * 40), [])
        self.assertEqual(f.feed(b"xxx\nok\n"), [b"ok"])
        self.assertEqual(f.errors, 1)


class TestSchema(unittest.TestCase):
    def test_valid_roundtrip(self):
        data = parse_frame(frame())
        packet = telemetry_pb2.TelemetryPacket.FromString(to_protobuf(data))
        self.assertEqual(packet.seq, 1)
        self.assertAlmostEqual(packet.temp, data["temp"], places=3)

    def test_invalid_frames_rejected(self):
        bad = [b"\xff\xfe", b"{potong", b"[1]", b"{}", frame(temp="panas"), frame(hum=130),
               frame(seq=True), frame(seq=-1), frame(temp=float("nan")), frame(node_id=""),
               frame(node_id="\ud800")]
        for item in bad:
            with self.subTest(item=item[:40]), self.assertRaises(TelemetryError):
                parse_frame(item)


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_archive_rotation(self):
        archive = CborArchive(self.dir / "a.cbor", max_bytes=500, backups=2)
        for i in range(30):
            archive.append(make_payload(i))
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, ["a.cbor", "a.cbor.1", "a.cbor.2"])
        for name in names:
            self.assertLessEqual((self.dir / name).stat().st_size, 500)
        self.assertEqual(list(read_records(self.dir / "a.cbor"))[-1][2]["seq"], 29)

    def test_fifo_keeps_failed_rows_across_restart(self):
        queue = StoreForward(self.dir / "q.db")
        for item in (b"1", b"2", b"3"):
            queue.store(item)
        sent = []

        def flaky(payload):
            if payload == b"2":
                return False
            sent.append(payload)
            return True

        self.assertEqual(queue.flush(flaky), 1)
        queue.close()
        queue = StoreForward(self.dir / "q.db")
        self.assertEqual(queue.pending(), 2)
        queue.flush(lambda p: sent.append(p) or True)
        self.assertEqual(sent, [b"1", b"2", b"3"])
        self.assertEqual(queue.pending(), 0)
        queue.close()

    def test_gateway_counts_good_and_bad(self):
        queue = StoreForward(self.dir / "q.db")
        gateway = Gateway("x", 115200, CborArchive(self.dir / "a.cbor"), queue, threading.Event())
        with self.assertLogs("gateway"):
            self.assertTrue(gateway.handle_frame(frame()))
            self.assertFalse(gateway.handle_frame(b"rusak"))
        self.assertEqual((gateway.ok, gateway.rejected, queue.pending()), (1, 1, 1))
        queue.close()


if __name__ == "__main__":
    unittest.main()
