import asyncio
import base64

import pytest

from metta.app_backend.job_runner import coworld_play_proxy

pytestmark = pytest.mark.asyncio


async def test_proxy_decodes_path_and_query_before_forwarding(monkeypatch: pytest.MonkeyPatch) -> None:
    upstream_request_line = asyncio.Future()

    async def upstream_handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        header = await reader.readuntil(b"\r\n\r\n")
        upstream_request_line.set_result(header.split(b"\r\n", 1)[0].decode())
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    upstream = await asyncio.start_server(upstream_handler, "127.0.0.1", 0)
    upstream_port = upstream.sockets[0].getsockname()[1]
    monkeypatch.setenv("COWORLD_PROXY_TARGET_HOST", "127.0.0.1")
    monkeypatch.setenv("COWORLD_PROXY_TARGET_PORT", str(upstream_port))

    proxy = await asyncio.start_server(coworld_play_proxy._handle_connection, "127.0.0.1", 0)
    proxy_port = proxy.sockets[0].getsockname()[1]

    target_path = "/player?slot=0&token=token-0"
    encoded_path = base64.urlsafe_b64encode(target_path.encode()).decode().rstrip("=")
    reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
    writer.write(
        f"GET /__coworld_proxy/{encoded_path} HTTP/1.1\r\nHost: example.com\r\nConnection: close\r\n\r\n".encode()
    )
    await writer.drain()
    response = await reader.read()
    writer.close()
    await writer.wait_closed()

    proxy.close()
    upstream.close()
    await proxy.wait_closed()
    await upstream.wait_closed()

    assert await upstream_request_line == "GET /player?slot=0&token=token-0 HTTP/1.1"
    assert response == b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
