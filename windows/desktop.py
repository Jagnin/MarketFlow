"""Bundled local server. Only the native parent owns the lifetime of this process."""

import asyncio
import http.client
import json
import os
import socket
import sys
import threading
from pathlib import Path

import uvicorn

HOST = "127.0.0.1"
PREFERRED = 17860


def bind() -> socket.socket:
    # Own the socket before checking readiness. Never open an unrelated server
    # just because it is already listening on our usual port.
    for port in (*range(PREFERRED, PREFERRED + 10), 0):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((HOST, port))
            sock.listen()
            return sock
        except OSError:
            sock.close()
    raise OSError("No available loopback port")


def healthy(port: int) -> bool:
    connection = http.client.HTTPConnection(HOST, port, timeout=5)
    try:
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        return response.status == 200 and json.loads(response.read(1024)) == {
            "status": "ok",
            "app": "MarketFlow",
        }
    finally:
        connection.close()


def monitor(server: uvicorn.Server) -> None:
    # Parent writes one STOP line, or the pipe closes if the tray process dies.
    try:
        sys.stdin.buffer.readline(64)
    finally:
        server.should_exit = True


async def serve(server: uvicorn.Server, sock: socket.socket) -> int:
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        while not server.started and not task.done():
            await asyncio.sleep(0.05)
        if task.done() or not await asyncio.to_thread(healthy, sock.getsockname()[1]):
            return fail("data")
        print("READY", sock.getsockname()[1], flush=True)
        threading.Thread(target=monitor, args=(server,), daemon=True).start()
        await task
        return 0
    finally:
        server.should_exit = True
        await task


def fail(code: str) -> int:
    print("ERROR", code, flush=True)
    return 1


def main() -> int:
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    if not local.is_absolute():
        return fail("data")
    home = local / "MarketFlow" / "UserData"
    os.environ["MARKETFLOW_DESKTOP_HOME"] = str(home)
    root = Path(__file__).resolve().parent
    if not (root / "frontend/dist/index.html").is_file():
        return fail("startup")
    try:
        home.mkdir(parents=True, exist_ok=True)
        # Configuration is opt-in. Keep an existing .env and samples intact.
        try:
            with (home / ".env.example").open("xb") as sample:
                sample.write((root / ".env.example").read_bytes())
        except FileExistsError:
            pass
    except OSError:
        return fail("data")

    from app.main import create_app

    try:
        application = create_app()
    except ValueError, OSError:
        return fail("config")
    try:
        sock = bind()
    except OSError:
        return fail("port")
    with sock:
        config = uvicorn.Config(
            application,
            host=HOST,
            port=sock.getsockname()[1],
            access_log=False,
            proxy_headers=False,
            log_level="error",
            ws="none",
        )
        return asyncio.run(serve(uvicorn.Server(config), sock))


if __name__ == "__main__":
    try:
        result = main()
    except Exception:
        result = fail("startup")
    sys.exit(result)
