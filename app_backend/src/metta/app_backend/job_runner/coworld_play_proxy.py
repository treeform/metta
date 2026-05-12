from __future__ import annotations

import asyncio
import base64
import os

ENCODED_PATH_PREFIX = "/__coworld_proxy/"


def _decode_target_path(path: str) -> str:
    if not path.startswith(ENCODED_PATH_PREFIX):
        return path
    encoded = path.removeprefix(ENCODED_PATH_PREFIX)
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(f"{encoded}{padding}").decode()


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    writer.close()
    await writer.wait_closed()


async def _handle_connection(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    header = await reader.readuntil(b"\r\n\r\n")
    request_line, rest = header.split(b"\r\n", 1)
    method, raw_path, version = request_line.decode().split(" ", 2)
    target_path = _decode_target_path(raw_path)

    upstream_reader, upstream_writer = await asyncio.open_connection(
        os.environ["COWORLD_PROXY_TARGET_HOST"],
        int(os.environ["COWORLD_PROXY_TARGET_PORT"]),
    )
    upstream_writer.write(f"{method} {target_path} {version}\r\n".encode() + rest)
    await upstream_writer.drain()

    upstream_task = asyncio.create_task(_pipe(upstream_reader, writer))
    downstream_task = asyncio.create_task(_pipe(reader, upstream_writer))
    done, pending = await asyncio.wait(
        {upstream_task, downstream_task},
        return_when=asyncio.FIRST_COMPLETED,
    )
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    for task in done:
        task.result()


async def _main() -> None:
    server = await asyncio.start_server(
        _handle_connection,
        "0.0.0.0",
        int(os.environ["COWORLD_PROXY_LISTEN_PORT"]),
    )
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(_main())
