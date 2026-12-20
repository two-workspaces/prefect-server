# Railway wrapper: starts the Prefect server as `prefect server start` does in the foreground
# (one process: API, UI and background services), but on a socket that takes both IPv6 and IPv4.
# `prefect server start --host ::` listens on IPv6 only (asyncio sets IPV6_V6ONLY), and Railway
# needs both: the private network (the worker) is IPv6, the public edge and the healthcheck IPv4.
# Check at upgrades: upstream's foreground start is prefect/cli/_server_utils.py:_run_in_foreground.
import os
import socket

import prefect
import uvicorn
from prefect.server.api.server import create_app
from prefect.settings import get_current_settings

settings = get_current_settings()
port = int(os.environ["PORT"])

sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
sock.bind(("::", port))

config = uvicorn.Config(
    app=create_app(final=True, webserver_only=False),
    host="::",
    port=port,
    timeout_keep_alive=settings.server.api.keepalive_timeout,
    ws_ping_interval=20.0,
    ws_ping_timeout=20.0,
    log_level=(settings.server.logging_level or "INFO").lower(),
    proxy_headers=True,
    forwarded_allow_ips="*",
)
print(f"[railway] Prefect {prefect.__version__} server on port {port} (IPv4 and IPv6)", flush=True)
uvicorn.Server(config).run(sockets=[sock])
