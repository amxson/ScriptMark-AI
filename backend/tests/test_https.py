"""HTTPS option: TLS 1.3 only."""
import socket
import ssl
import threading
import time

import pytest
import uvicorn

import serve


def test_https_accepts_tls13_and_refuses_older(tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "CERTS", tmp_path)
    monkeypatch.setenv("SCRIPTMARK_WORKER", "0")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(serve.config(port, https=True))
    threading.Thread(target=server.run, daemon=True).start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)

        def handshake(version):
            context = ssl.create_default_context(cafile=str(tmp_path / "localhost.crt"))
            context.minimum_version = context.maximum_version = version
            with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
                with context.wrap_socket(raw, server_hostname="localhost") as tls:
                    return tls.version()

        assert handshake(ssl.TLSVersion.TLSv1_3) == "TLSv1.3"
        with pytest.raises((ssl.SSLError, ConnectionError)):
            handshake(ssl.TLSVersion.TLSv1_2)
    finally:
        server.should_exit = True
