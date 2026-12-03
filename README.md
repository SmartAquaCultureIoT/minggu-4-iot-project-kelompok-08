<<<<<<< HEAD
# Lab-3 IoT: Edge Gateway, Serial Ingestion, Docker & Serialisasi

Alur: `ESP32/simulator -> serial -> validasi JSON -> arsip CBOR + antrean SQLite (Protobuf) -> MQTT`

## 1. Persiapan (sekali saja)
Butuh VS Code, Python 3.10-3.13 (`brew install python@3.11`), dan Docker Desktop (untuk langkah 4).

1. Ekstrak zip, lalu di VS Code pilih **File > Open Folder** dan buka folder `lab03_minggu_04_edge_gateway`.
2. Pasang ekstensi yang disarankan (Python dan Python Debugger).
3. Buka Terminal VS Code, jalankan: `bash setup.sh` (perlu internet). Hasil akhirnya harus `OK`.

`protoc` tidak perlu dipasang terpisah; `setup.sh` memakai `grpcio-tools` untuk membuat `telemetry_pb2.py`.

## 2. Jalankan dengan simulator
Panel **Run and Debug** (Cmd+Shift+D) > pilih **Simulator + Gateway** > F5.

Atau dua terminal:

    source .venv/bin/activate
    python simulated_sender.py          # terminal 1
    python gateway_service.py           # terminal 2

Port virtual selalu `/tmp/ttyIoT`, jadi nama port tidak perlu disalin.
Peringatan "Broker ... " atau antrean tertunda itu wajar selama Mosquitto belum jalan.

## 3. Benchmark
Konfigurasi **4. Benchmark**, atau `python benchmark_serialization.py`.
Hasil: `hasil/grafik_benchmark.png` dan `hasil/benchmark.csv`.

Skenario kuota bisa diubah, contoh:
`python benchmark_serialization.py --sensors 10 --interval 60 --kb 1000 --price 25`

## 4. Docker
Pastikan Docker Desktop aktif, dan hentikan gateway lokal (keduanya memakai folder `data/`).

    docker compose up -d --build
    docker compose ps
    docker compose logs -f gateway-bridge
    docker compose exec mosquitto mosquitto_sub -t 'iot/lab03/#' -F '%t %l byte'
    docker compose down

Ada tiga kontainer: `gateway-bridge`, `local-broker`, dan `sensor-simulator`
(tambahan, karena port virtual di Mac tidak bisa diteruskan ke kontainer).

## 5. ESP32 fisik
Unggah firmware: buka folder `firmware/` dengan ekstensi PlatformIO, lalu **Upload**.
Tutup Serial Monitor sesudahnya. Cek port: `ls /dev/cu.*`

- **Tanpa Docker:** konfigurasi **3. Gateway (ESP32 USB)**, atau
  `python gateway_service.py --port /dev/cu.usbserial-0001`
- **Dengan Docker di Mac:** jalankan jembatan di terminal tersendiri, lalu stack-nya:

      python serial_tcp_bridge.py --port auto
      SERIAL_PORT=socket://host.docker.internal:7000 docker compose up -d --build

- **Linux / Raspberry Pi** (device dipasang langsung ke kontainer):

      HOST_UID=$(id -u) docker compose -f docker-compose.yml -f docker-compose.linux.yml up -d --build

## 6. Bahan bukti untuk laporan
| Soal | Cara mendemonstrasikan | Kode |
|---|---|---|
| C2 | Tabel "Rincian byte per field" pada benchmark | `benchmark_serialization.py` |
| C3 | Jalankan gateway, lalu `python baca_arsip.py` dan `ls -l data/`; rotasi tiap 10 KB (sekitar 2-3 menit) | `cbor_archive.py` |
| C5 | Saat berjalan, hentikan simulator, tunggu 10 detik, jalankan lagi (atau cabut-pasang USB) | `Gateway.run()` |
| C6 | `docker compose stop mosquitto`, tunggu, lalu `docker compose start mosquitto` | `store_forward.py`, `mqtt_forwarder.py` |

C6 tanpa stack penuh: jalankan simulator + gateway lokal, lalu `docker compose up -d mosquitto`.
Uji framing error: konfigurasi **6. Simulator frame rusak** + **2. Gateway (simulator)**.

## 7. Konfigurasi (variabel lingkungan)
| Variabel | Bawaan |
|---|---|
| `SERIAL_PORT` | `/tmp/ttyIoT` (Docker: `socket://simulator:7000`) |
| `BAUDRATE` | `115200` |
| `MQTT_HOST` / `MQTT_PORT` | `localhost` / `1883` (`MQTT_HOST=` kosong: MQTT mati, data tetap diantrekan) |
| `MQTT_HOST_PORT` | `1883`, port broker Docker di Mac; ganti bila bentrok |
| `ARCHIVE_MAX_BYTES` / `ARCHIVE_BACKUPS` | `10240` / `5` (cadangan tertua tertimpa) |
| `DATA_DIR` | `data/` |

## 8. Perbedaan dari modul
- Salah ketik hasil salin PDF (spasi di dalam string, tanda kutip) sudah diperbaiki.
- Firmware kini mengirim `seq`, sama dengan simulator dan skema Protobuf.
- `timestamp` firmware adalah detik sejak ESP32 menyala; simulator memakai waktu epoch.
  Waktu penerimaan sebenarnya ada pada `received_at` di arsip.
- Benchmark mengukur encode Protobuf termasuk pembuatan objek agar adil; angka cara modul tetap ditampilkan.
- Ukuran hasil ukur bisa berbeda dari angka asumsi soal C4 (130 B dan 42 B). Untuk C4 pakai angka soal.
- Pengiriman MQTT bersifat *at-least-once*: data bisa ganda setelah koneksi putus; kenali lewat `node_id` + `seq`
  (`seq` kembali ke awal bila perangkat dinyalakan ulang).

## Kendala umum
- `command not found: python`: aktifkan venv (`source .venv/bin/activate`).
- Port ESP32 *busy*: tutup Serial Monitor atau program lain.
- Port 1883 terpakai: `MQTT_HOST_PORT=1884 docker compose up -d` (gateway lokal: `MQTT_PORT=1884`).
=======
# minggu-4-iot-project-kelompok-08
>>>>>>> 19efd62a5c18e310bcf02bf6776b0a7e1b7fccc8
