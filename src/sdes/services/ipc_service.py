"""
SDES IPC Service — WebSocket Bridge + Dashboard Server
========================================================
Bridges the ZeroMQ message bus to WebSocket clients (browser dashboard).

Architecture:
    ZeroMQ (internal)  →  IPC Service  →  WebSocket (browser)
    
    The IPC service subscribes to all relevant topics on the ZeroMQ bus,
    aggregates the data, and pushes it to connected WebSocket clients
    at the configured refresh rate (10 Hz).

This service also serves the static HTML/CSS/JS dashboard files
via an embedded HTTP server, so the entire dashboard is self-contained.

Subsystem: SYS-06 (Instrument Panel Cluster)
Traces to: REQ-IPC-001 through REQ-IPC-006
Publishes: ipc/input (rider button events from dashboard)
Subscribes: ipc/display (aggregated from VCU)
"""

import asyncio
import json
import time
import logging
import threading
from pathlib import Path

import websockets
from websockets.server import serve

from sdes.core.config import load_config
from sdes.core.message_bus import Subscriber

logger = logging.getLogger("sdes-ipc")

# Dashboard static files directory
DASHBOARD_DIR = Path(__file__).parent.parent.parent.parent / "dashboard"


class IPCService:
    """IPC Service — bridges ZeroMQ to WebSocket for browser dashboard.
    
    Runs two threads:
    1. ZeroMQ subscriber thread: listens for ipc/display messages
    2. Asyncio event loop: WebSocket server + HTTP file server
    """

    def __init__(self, config_path: str | None = None):
        self.config = load_config(config_path)
        self.port = self.config.ipc.websocket_port
        self.latest_data: dict = {}
        self.connected_clients: set = set()
        self._zmq_thread: threading.Thread | None = None
        self._running = False

        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [sdes-ipc] %(levelname)s: %(message)s",
            datefmt="%H:%M:%S",
        )

    def run(self):
        """Start the IPC service."""
        logger.info(f"{'='*60}")
        logger.info(f"  SDES IPC Dashboard Service")
        logger.info(f"  WebSocket: ws://localhost:{self.port}")
        logger.info(f"  Dashboard: http://localhost:{self.port + 1}")
        logger.info(f"{'='*60}")

        self._running = True

        # Start ZeroMQ subscriber in background thread
        self._zmq_thread = threading.Thread(
            target=self._zmq_listener,
            daemon=True,
            name="ipc-zmq-listener",
        )
        self._zmq_thread.start()

        # Run asyncio event loop (WebSocket + HTTP) in main thread
        try:
            asyncio.run(self._async_main())
        except KeyboardInterrupt:
            logger.info("Shutting down IPC service...")
            self._running = False

    def _zmq_listener(self):
        """Background thread: subscribe to ZeroMQ and update latest_data."""
        sub = Subscriber(
            "sdes-ipc",
            host=self.config.message_bus.host,
            port=self.config.message_bus.sub_port,
        )
        sub.connect()
        sub.subscribe("ipc/display")
        sub.subscribe("safety/alert")
        sub.subscribe("vehicle/state")

        logger.info("ZeroMQ listener started, subscribed to ipc/display")

        while self._running:
            msg = sub.receive(timeout_ms=100)
            if msg:
                if msg.topic == "ipc/display":
                    self.latest_data = msg.data
                elif msg.topic == "safety/alert":
                    # Merge alert into latest data
                    if "alerts" not in self.latest_data:
                        self.latest_data["alerts"] = []
                    self.latest_data["alerts"].append(msg.data)
                elif msg.topic == "vehicle/state":
                    self.latest_data["vehicle_state"] = msg.data.get("state", "OFF")

        sub.close()

    async def _async_main(self):
        """Asyncio main: run WebSocket server + HTTP server + push loop."""
        # Start WebSocket server
        ws_server = await serve(
            self._ws_handler,
            "0.0.0.0",
            self.port,
        )
        logger.info(f"WebSocket server listening on ws://0.0.0.0:{self.port}")

        # Start HTTP file server for dashboard
        http_task = asyncio.create_task(self._serve_http())

        # Start data push loop
        push_task = asyncio.create_task(self._push_loop())

        await asyncio.gather(ws_server.wait_closed(), push_task, http_task)

    async def _ws_handler(self, websocket):
        """Handle a WebSocket client connection."""
        self.connected_clients.add(websocket)
        client_addr = websocket.remote_address
        logger.info(f"Dashboard connected: {client_addr} (total: {len(self.connected_clients)})")

        try:
            async for message in websocket:
                # Handle messages from dashboard (button presses)
                try:
                    data = json.loads(message)
                    logger.info(f"Dashboard input: {data}")
                    # Could forward to ZeroMQ as ipc/input topic
                except json.JSONDecodeError:
                    pass
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            self.connected_clients.discard(websocket)
            logger.info(f"Dashboard disconnected: {client_addr} (total: {len(self.connected_clients)})")

    async def _push_loop(self):
        """Push data to all connected WebSocket clients at 10 Hz."""
        while self._running:
            if self.connected_clients and self.latest_data:
                message = json.dumps({
                    "type": "telemetry",
                    "timestamp": time.time(),
                    "data": self.latest_data,
                })
                # Send to all connected clients
                disconnected = set()
                for ws in self.connected_clients.copy():
                    try:
                        await ws.send(message)
                    except websockets.exceptions.ConnectionClosed:
                        disconnected.add(ws)
                self.connected_clients -= disconnected

            await asyncio.sleep(0.1)  # 10 Hz

    async def _serve_http(self):
        """Simple HTTP server to serve dashboard static files."""
        from aiohttp import web

        app = web.Application()

        async def serve_file(request):
            """Serve static files from dashboard directory."""
            path = request.match_info.get("path", "index.html")
            if not path or path == "/":
                path = "index.html"

            file_path = DASHBOARD_DIR / path
            if file_path.exists() and file_path.is_file():
                content_type = "text/html"
                if path.endswith(".css"):
                    content_type = "text/css"
                elif path.endswith(".js"):
                    content_type = "application/javascript"
                elif path.endswith(".svg"):
                    content_type = "image/svg+xml"

                return web.Response(
                    body=file_path.read_bytes(),
                    content_type=content_type,
                )
            return web.Response(status=404, text="Not found")

        app.router.add_get("/", serve_file)
        app.router.add_get("/{path:.*}", serve_file)

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", self.port + 1)
        await site.start()
        logger.info(f"HTTP dashboard server on http://0.0.0.0:{self.port + 1}")

        # Keep running
        while self._running:
            await asyncio.sleep(1)


def main():
    """Entry point for sdes-ipc command."""
    service = IPCService()
    service.run()


if __name__ == "__main__":
    main()
