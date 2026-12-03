"""Server TCP kecil: menyiarkan byte yang sama ke semua klien tersambung."""
import socket
import threading


class TcpFanout:
    def __init__(self, host, port):
        self._server = socket.create_server((host, port))
        self.port = self._server.getsockname()[1]
        self._clients = []
        self._lock = threading.Lock()
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                conn, addr = self._server.accept()
            except OSError:
                return
            conn.settimeout(1.0)
            with self._lock:
                self._clients.append(conn)
            print(f"[TCP] Klien tersambung: {addr[0]}:{addr[1]}", flush=True)

    def send(self, data):
        with self._lock:
            for conn in list(self._clients):
                try:
                    conn.sendall(data)
                except OSError:
                    conn.close()
                    self._clients.remove(conn)
                    print("[TCP] Klien terputus", flush=True)

    def drop_clients(self):
        with self._lock:
            for conn in self._clients:
                conn.close()
            self._clients.clear()

    def close(self):
        self._server.close()
        self.drop_clients()
