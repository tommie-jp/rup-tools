"""Serve a model CPU over TCP from a thread."""
import contextlib
import socket
import threading

from rup.sim import serve


@contextlib.contextmanager
def tcp_cpu(cpu):
    """Yield a socket:// URL that reaches `cpu`."""
    stop = threading.Event()
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(5)

        def accept():
            conn, _ = server.accept()
            with conn, contextlib.suppress(ConnectionError):
                conn.setblocking(False)
                serve(cpu, conn, conn.recv, conn.send, should_stop=stop.is_set)

        thread = threading.Thread(target=accept, daemon=True)
        thread.start()
        yield f"socket://127.0.0.1:{server.getsockname()[1]}"
        stop.set()
        thread.join(5)
