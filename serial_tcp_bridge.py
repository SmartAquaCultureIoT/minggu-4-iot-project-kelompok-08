"""Jembatan USB serial -> TCP, dijalankan di macOS (di luar Docker).

Docker Desktop di macOS tidak dapat memasang /dev/cu.* ke kontainer, sehingga
kontainer membaca port serial lewat socket://host.docker.internal:7000.

Contoh: python serial_tcp_bridge.py --port auto
"""
import argparse
import signal
import sys
import time

import serial

from gateway_service import resolve_port
from tcp_fanout import TcpFanout


def main():
    parser = argparse.ArgumentParser(description="Jembatan serial ke TCP")
    parser.add_argument("--port", default="auto")
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--tcp-port", type=int, default=7000)
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    server = TcpFanout(args.host, args.tcp_port)
    print(f"[BRIDGE] TCP di {args.host}:{server.port}", flush=True)
    try:
        while True:
            try:
                port = resolve_port(args.port)
                with serial.serial_for_url(port, baudrate=args.baudrate, timeout=0.2) as link:
                    print(f"[BRIDGE] Serial terhubung: {port}", flush=True)
                    while True:
                        data = link.read(max(1, link.in_waiting))
                        if data:
                            server.send(data)
            except (serial.SerialException, OSError) as exc:
                print(f"[BRIDGE] Serial bermasalah: {exc}. Coba lagi 2 detik", flush=True)
                server.drop_clients()  # agar gateway ikut tahu koneksi putus
                time.sleep(2)
    except KeyboardInterrupt:
        print("\n[BRIDGE] Dihentikan")
    finally:
        server.close()


if __name__ == "__main__":
    main()
