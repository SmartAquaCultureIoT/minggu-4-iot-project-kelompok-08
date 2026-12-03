"""Membaca file arsip CBOR (bahan tangkapan layar C3).

Contoh: python baca_arsip.py data/telemetry_archive.cbor --limit 5
"""
import argparse
import sys
from pathlib import Path

import cbor2


def read_records(path):
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        f.seek(0)
        # cbor2 5.7 membaca tanpa buffer, jadi f.tell() tepat di batas rekaman
        decoder = cbor2.CBORDecoder(f)
        while f.tell() < size:
            offset = f.tell()
            try:
                record = decoder.decode()
                yield record["received_at"], record["payload"], cbor2.loads(record["payload"])
            except (cbor2.CBORDecodeError, KeyError, TypeError) as exc:
                print(f"[!] Rekaman rusak/terpotong mulai byte ke-{offset}: {exc}", file=sys.stderr)
                return


def hexdump(data, rows=6):
    for i in range(0, min(len(data), rows * 16), 16):
        chunk = data[i:i + 16]
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"{i:08x}  {chunk.hex(' '):<47}  |{text}|")


def main():
    parser = argparse.ArgumentParser(description="Pembaca arsip telemetri CBOR")
    parser.add_argument("file", nargs="?", default="data/telemetry_archive.cbor")
    parser.add_argument("--limit", type=int, default=5, help="jumlah rekaman terakhir")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        sys.exit(f"File belum ada: {path} (jalankan gateway dahulu)")

    records = list(read_records(path))
    print(f"File   : {path} ({path.stat().st_size} byte, {len(records)} rekaman)\n")
    print("Hexdump awal file:")
    hexdump(path.read_bytes())
    print(f"\n{args.limit} rekaman terakhir:")
    for received_at, raw, data in records[-args.limit:]:
        print(f"{received_at}  [{len(raw)} byte CBOR]  {data}")

    family = sorted(path.parent.glob(path.name + "*"))
    print("\nFile hasil rotasi:")
    for item in family:
        print(f"  {item.name:<28} {item.stat().st_size:>7} byte")


if __name__ == "__main__":
    main()
