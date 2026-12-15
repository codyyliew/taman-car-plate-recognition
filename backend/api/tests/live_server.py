import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import uvicorn
from fastapi import FastAPI

STARTUP_POLLS = 500


def bound_socket() -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    return listener


def wait_until_started(server: uvicorn.Server, thread: threading.Thread) -> None:
    for _ in range(STARTUP_POLLS):
        if server.started:
            return
        thread.join(0.01)
    raise TimeoutError("live server did not start")


@contextmanager
def serving(app: FastAPI) -> Iterator[str]:
    listener = bound_socket()
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=1))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        wait_until_started(server, thread)
        host, port = listener.getsockname()
        yield f"http://{host}:{port}"
    finally:
        server.should_exit = True
        thread.join()
        listener.close()
