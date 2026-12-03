"""Simulator node sensor ESP32.

Mode pty (macOS/Linux): membuat port serial virtual, dengan tautan tetap /tmp/ttyIoT.
Mode tcp             : dipakai oleh kontainer Docker (socket://simulator:7000).
"""
import argparse
import json
import os
import random
import signal
import sys
import time

from tcp_fanout import TcpFanout


def make_payload(seq):
    return {
        "node_id": "ESP32_VIRTUAL_01",
        "timestamp": int(time.time()),
        "seq": seq,
        "temp": round(random.uniform(26.0, 31.5), 2),
        "hum": round(random.uniform(70.0, 85.0), 1),
        "lux": random.randint(250, 950),
        "battery": round(random.uniform(3.75, 4.15), 2),
        "status": "ONLINE",
    }


def open_pty(link):
    import pty
    import tty

    master, slave = pty.openpty()
    tty.setraw(slave)  # tanpa echo dan tanpa konversi newline
    os.set_blocking(master, False)
    name = os.ttyname(slave)
    if os.path.islink(link):
        os.unlink(link)
    elif os.path.exists(link):
        sys.exit(f"{link} sudah ada dan bukan tautan simbolik; pakai --link lain")
    os.symlink(name, link)
    print(f"[SIMULATOR] Port serial virtual siap: {link} -> {name}", flush=True)
    return master, slave


def main():
    parser = argparse.ArgumentParser(description="Simulator sensor serial")
    parser.add_argument("--mode", choices=("pty", "tcp"), default="pty")
    parser.add_argument("--link", default="/tmp/ttyIoT", help="nama tetap port virtual")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--tcp-port", type=int, default=7000)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--corrupt-rate", type=float, default=0.0,
                        help="peluang 0..1 mengirim frame rusak (uji framing error)")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    master = server = None
    if args.mode == "pty":
        master, _slave = open_pty(args.link)  # _slave tetap terbuka selama berjalan
    else:
        server = TcpFanout(args.host, args.tcp_port)
        print(f"[SIMULATOR] Server TCP di {args.host}:{server.port}", flush=True)

    seq = 0
    try:
        while True:
            seq += 1
            payload = make_payload(seq)
            frame = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
            if random.random() < args.corrupt_rate:
                frame = frame[: len(frame) // 2] + b"\xff\xfe\n"
                print(f"[SIMULATOR -> TX] frame rusak (seq={seq})", flush=True)
            else:
                print(f"[SIMULATOR -> TX] {payload}", flush=True)
            if server:
                server.send(frame)
            else:
                try:
                    os.write(master, frame)
                except BlockingIOError:
                    print("[SIMULATOR] Buffer penuh (gateway belum membaca)", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[SIMULATOR] Dihentikan")
    finally:
        if server:
            server.close()
        elif os.path.islink(args.link):
            os.unlink(args.link)


if __name__ == "__main__":
    main()
