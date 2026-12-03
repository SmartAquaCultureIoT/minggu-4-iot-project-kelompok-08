# syntax=docker/dockerfile:1

# ---- Tahap 1: kompilasi proto dan unduh dependensi ----
FROM python:3.11-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir grpcio-tools==1.78.0
COPY telemetry.proto .
RUN python -m grpc_tools.protoc -I. --python_out=. telemetry.proto

# ---- Tahap 2: image runtime yang ramping ----
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY --from=builder /install /usr/local
COPY gateway_service.py schema.py cbor_archive.py store_forward.py mqtt_forwarder.py \
     simulated_sender.py tcp_fanout.py baca_arsip.py ./
COPY --from=builder /build/telemetry_pb2.py .
RUN useradd --create-home --uid 1000 --groups dialout gateway \
 && mkdir -p /app/data && chown gateway /app/data
USER gateway
CMD ["python", "gateway_service.py"]
