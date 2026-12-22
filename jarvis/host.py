"""Electron child. Serve the authenticated API and local IPC through the same routes."""

import asyncio
import json
import socket
import sys
import threading

import httpx
import uvicorn

from .config import Settings
from .server import create_app


def main():
    if sys.stdin.isatty() or sys.stdout.isatty():
        raise SystemExit("Use python -m jarvis serve in a terminal.")
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    cfg = Settings()
    cfg.prepare()
    app = create_app(cfg)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=cfg.port,
            access_log=False,
            proxy_headers=False,
            ws_max_size=4096,
            ws_per_message_deflate=False,
            limit_concurrency=48,
            timeout_graceful_shutdown=5,
            log_level="warning",
        )
    )

    async def serve(sock):
        loop = asyncio.get_running_loop()
        tasks = set()
        token = cfg.token()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=cfg.base_url,
            headers={"Authorization": "Bearer " + token},
            trust_env=False,
        ) as client:

            async def handle(req):
                ident = req["id"]
                try:
                    method = req["method"]
                    path = req["path"]
                    if (
                        method not in ("GET", "POST", "DELETE")
                        or not path.startswith("/v1/")
                        or ".." in path
                    ):
                        raise ValueError
                    kwargs = {"json": req.get("body", {})} if method == "POST" else {}
                    response = await client.request(method, path, **kwargs)
                    data = response.json()
                    msg = (
                        {"id": ident, "value": data}
                        if response.is_success
                        else {"id": ident, "error": data.get("error", "Action failed")}
                    )
                except Exception:
                    msg = {
                        "id": ident,
                        "error": "Local service error. Check the Activity log or restart JARVIS.",
                    }
                print(json.dumps(msg), flush=True)

            def dispatch(req):
                task = asyncio.create_task(handle(req))
                tasks.add(task)
                task.add_done_callback(tasks.discard)

            def watch():
                try:
                    for line in sys.stdin.buffer:
                        req = json.loads(line)
                        if isinstance(req, dict) and isinstance(req.get("id"), int):
                            loop.call_soon_threadsafe(dispatch, req)
                finally:
                    server.should_exit = True

            runner = asyncio.create_task(server.serve(sockets=[sock]))
            while not server.started and not runner.done():  # noqa: ASYNC110 - Uvicorn exposes a flag
                await asyncio.sleep(0.02)
            if server.started:
                print(
                    json.dumps(
                        {"port": cfg.port, "token": token, "timeout": cfg.model_timeout + 35}
                    ),
                    flush=True,
                )
                threading.Thread(target=watch, name="desktop-owner", daemon=True).start()
            await runner
            for task in list(tasks):
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", cfg.port))
        sock.listen(64)
        asyncio.run(serve(sock))


if __name__ == "__main__":
    main()
