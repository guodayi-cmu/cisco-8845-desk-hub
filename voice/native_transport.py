#!/usr/bin/env python3
"""JSONL client transport to Codex's existing managed Unix-socket daemon.

The protocol/architecture follows Codex App Server's documented Unix WebSocket
transport and mjtomei/voip's separation of controller and voice lifetimes. This
process is only a connection: exiting it never terminates the task daemon.
"""
import argparse
import asyncio
import sys

from websockets.asyncio.client import unix_connect

MAX_MESSAGE = 4 * 1024 * 1024


async def relay(path):
    loop = asyncio.get_running_loop()
    source = asyncio.StreamReader(limit=MAX_MESSAGE)
    incoming_pipe, _ = await loop.connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(source), sys.stdin.buffer)
    try:
        async with unix_connect(path, compression=None, max_size=MAX_MESSAGE) as connection:
            async def requests():
                while line := await source.readline():
                    await connection.send(line.decode("utf-8").rstrip("\r\n"))

            async def responses():
                async for message in connection:
                    body = message.encode("utf-8") if isinstance(message, str) else message
                    sys.stdout.buffer.write(body + b"\n")
                    sys.stdout.buffer.flush()

            tasks = [asyncio.create_task(requests()), asyncio.create_task(responses())]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        incoming_pipe.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(relay(args.socket))
    except (OSError, ValueError):
        print("Codex task service connection failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
