"""Serve the model CPU in real time, over TCP or any pair of read/write calls."""
import contextlib
import select
import socket
import threading
import time


def serve(cpu, fd, recv, send, stop):
    """Feed `cpu` from `fd` until `stop` is set or the peer goes away."""
    last_rx = time.monotonic()
    while not stop.is_set():
        ready, _, _ = select.select([fd], [], [], 0.01)
        if ready:
            data = recv(4096)
            if not data:
                return
            cpu.rx(data)
            last_rx = time.monotonic()
        else:
            cpu.idle((time.monotonic() - last_rx) * 1000)
        if cpu.out:
            send(b"".join(cpu.out))
            cpu.out.clear()


@contextlib.contextmanager
def tcp_cpu(cpu):
    """Yield a socket:// URL that reaches `cpu`."""
    stop = threading.Event()
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(5)

        def accept():
            conn, _ = server.accept()
            with conn, contextlib.suppress(ConnectionError):
                serve(cpu, conn, conn.recv, conn.sendall, stop)

        thread = threading.Thread(target=accept, daemon=True)
        thread.start()
        yield f"socket://127.0.0.1:{server.getsockname()[1]}"
        stop.set()
        thread.join(5)
