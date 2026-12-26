"""A proxy that connects to package registries and to nothing else. Used only while dependencies are installed."""

import socket
import socketserver
import threading
from collections.abc import Iterator
from contextlib import contextmanager

REGISTRIES = frozenset({"pypi.org", "files.pythonhosted.org", "registry.npmjs.org"})
PORT = 3128
CHUNK = 65536


class _Handler(socketserver.StreamRequestHandler):
    timeout = 60

    def handle(self) -> None:
        request = self.rfile.readline(1024).decode("latin-1").split()
        while self.rfile.readline(8192).strip():
            pass
        host, _, port = (request[1] if len(request) > 1 else "").rpartition(":")
        if not request or request[0] != "CONNECT" or host not in REGISTRIES or port != "443":
            self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        try:
            remote = socket.create_connection((host, 443), timeout=30)
        except OSError:
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            return
        with remote:
            self.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n")
            back = threading.Thread(target=_copy, args=(remote, self.connection), daemon=True)
            back.start()
            _copy(self.connection, remote)
            back.join(timeout=60)


def _copy(source: socket.socket, target: socket.socket) -> None:
    try:
        while data := source.recv(CHUNK):
            target.sendall(data)
        target.shutdown(socket.SHUT_WR)
    except OSError:
        return


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


@contextmanager
def registry_proxy(port: int = PORT) -> Iterator[int]:
    """Run the proxy on this machine's loopback address until the block ends."""
    with _Server(("127.0.0.1", port), _Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
