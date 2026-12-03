"""Benchmark JSON vs CBOR vs Protocol Buffers: ukuran, waktu, dan kuota seluler.

Keluaran: tabel di terminal, hasil/benchmark.csv, hasil/grafik_benchmark.png
"""
import argparse
import csv
import json
import statistics
import time
from pathlib import Path

import cbor2
import matplotlib
from tabulate import tabulate

import telemetry_pb2

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Data uji standar telemetri stasiun cuaca (sesuai modul)
DATA = {
    "node_id": "ESP32_UNIB_01",
    "timestamp": 1794212500,
    "seq": 1024,
    "temp": 29.85,
    "hum": 78.4,
    "lux": 650,
    "battery": 3.95,
    "status": "ONLINE",
}


def measure(func, iterations, repeats):
    """Median waktu per operasi (mikrodetik) dari beberapa ulangan."""
    results = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        for _ in range(iterations):
            func()
        results.append((time.perf_counter() - t0) / iterations * 1e6)
    return statistics.median(results)


def run(iterations, repeats):
    packet = telemetry_pb2.TelemetryPacket(**DATA)
    codecs = {
        # nama: (encode, decode)
        "JSON": (lambda: json.dumps(DATA).encode("utf-8"), json.loads),
        "CBOR": (lambda: cbor2.dumps(DATA), cbor2.loads),
        # Termasuk membuat objek dari dict, agar setara dengan JSON dan CBOR
        "Protobuf": (lambda: telemetry_pb2.TelemetryPacket(**DATA).SerializeToString(),
                     telemetry_pb2.TelemetryPacket.FromString),
    }
    rows = []
    for name, (encode, decode) in codecs.items():
        blob = encode()
        rows.append({
            "format": name,
            "bytes": len(blob),
            "encode_us": measure(encode, iterations, repeats),
            "decode_us": measure(lambda: decode(blob), iterations, repeats),
        })
    serialize_only = measure(packet.SerializeToString, iterations, repeats)
    base = rows[0]["bytes"]
    for row in rows:
        row["reduction_pct"] = (base - row["bytes"]) / base * 100
    return rows, serialize_only


def add_quota(rows, sensors, interval, days, kb, price):
    messages = sensors * (86_400 / interval) * days
    for row in rows:
        row["kb_month"] = row["bytes"] * messages / kb
        row["rp_month"] = row["kb_month"] * price
    return messages


def breakdown():
    """Rincian komposisi byte: nama field vs nilai (bahan analisis)."""
    rows = []
    for key, value in DATA.items():
        rows.append([
            key,
            len(json.dumps(key)) + 1,
            len(json.dumps(value)),
            len(cbor2.dumps(key)),
            len(cbor2.dumps(value)),
            telemetry_pb2.TelemetryPacket(**{key: value}).ByteSize(),
        ])
    rows.append(["TOTAL FIELD"] + [sum(r[i] for r in rows) for i in range(1, 6)])
    return rows


def plot(rows, path):
    names = [r["format"] for r in rows]
    panels = [
        ("bytes", "Ukuran payload (byte)", "%.0f"),
        ("encode_us", "Waktu encode (µs)", "%.2f"),
        ("decode_us", "Waktu decode (µs)", "%.2f"),
        ("kb_month", "Kuota per bulan (KB)", "%.0f"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7))
    for ax, (key, title, fmt) in zip(axes.flat, panels):
        bars = ax.bar(names, [r[key] for r in rows], color=["#4C72B0", "#DD8452", "#55A868"])
        ax.bar_label(bars, fmt=fmt, padding=2)
        ax.set_title(title)
        ax.margins(y=0.15)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Benchmark Serialisasi IoT: JSON vs CBOR vs Protobuf")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Benchmark serialisasi IoT")
    parser.add_argument("--iterations", type=int, default=10_000)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--sensors", type=int, default=1)
    parser.add_argument("--interval", type=float, default=2.0, help="detik antar kiriman")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--kb", type=int, choices=(1000, 1024), default=1024)
    parser.add_argument("--price", type=float, default=25.0, help="rupiah per KB")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "hasil"))
    args = parser.parse_args()

    rows, serialize_only = run(args.iterations, args.repeats)
    messages = add_quota(rows, args.sensors, args.interval, args.days, args.kb, args.price)

    print("\n=============== HASIL BENCHMARK SERIALISASI IOT ===============")
    print(f"{args.iterations} iterasi, median dari {args.repeats} ulangan\n")
    print(tabulate(
        [[r["format"], r["bytes"], r["encode_us"], r["decode_us"], r["reduction_pct"]] for r in rows],
        headers=["Format", "Byte", "Encode (µs)", "Decode (µs)", "Reduksi (%)"],
        tablefmt="github", floatfmt=("", "", ".3f", ".3f", ".1f")))
    print(f"\nProtobuf, hanya SerializeToString() pada objek siap pakai (cara modul): "
          f"{serialize_only:.3f} µs")

    print(f"\nKuota: {args.sensors} sensor, tiap {args.interval:g} s, {args.days} hari = "
          f"{messages:,.0f} pesan; 1 KB = {args.kb} byte; Rp {args.price:g}/KB")
    print("(hanya payload, belum termasuk header MQTT/TCP/IP)\n")
    print(tabulate(
        [[r["format"], r["kb_month"], r["rp_month"]] for r in rows],
        headers=["Format", "KB/bulan", "Rp/bulan"], tablefmt="github", floatfmt=",.2f"))

    print("\nRincian byte per field:")
    print(tabulate(breakdown(), headers=[
        "Field", "JSON kunci", "JSON nilai", "CBOR kunci", "CBOR nilai", "Protobuf"],
        tablefmt="github"))
    print("(sisa selisih terhadap total payload berasal dari pembungkus objek: "
          "kurung, koma, spasi, atau header map)")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "benchmark.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    plot(rows, out / "grafik_benchmark.png")
    print(f"\nTersimpan: {out / 'benchmark.csv'} dan {out / 'grafik_benchmark.png'}\n")


if __name__ == "__main__":
    main()
