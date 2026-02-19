"""
Integration Tests — Service Lifecycle
========================================
Tests service start/stop, heartbeat publishing, and graceful shutdown.

Ref: REQ-VCU-002 (Service health monitoring)
"""

import time
import threading
import pytest

from sdes.core.config import ScooterConfig
from sdes.core.message_bus import ServiceNode, MessageBusProxy
from sdes.core.base_service import BaseService

# Use test ports
TEST_PUB_PORT = 15555
TEST_SUB_PORT = 15556


class MockService(BaseService):
    """Minimal concrete service for lifecycle testing."""

    def __init__(self, name="test-service", config_path=None):
        # Override config to use test ports
        super().__init__(name, config_path)
        self.config.message_bus.pub_port = TEST_PUB_PORT
        self.config.message_bus.sub_port = TEST_SUB_PORT
        self.setup_called = False
        self.tick_count = 0
        self.shutdown_called = False

    def setup(self):
        self.setup_called = True

    def tick(self):
        self.tick_count += 1
        # Stop after a few ticks for testing
        if self.tick_count >= 5:
            self._running = False

    def on_shutdown(self):
        self.shutdown_called = True


class TestServiceLifecycle:
    """Verify service start → run → stop lifecycle."""

    def test_service_setup_called(self, message_bus_proxy):
        """setup() should be called during service run."""
        svc = MockService()
        thread = threading.Thread(target=svc.run, daemon=True)
        thread.start()
        thread.join(timeout=5)

        assert svc.setup_called, "setup() must be called during run()"
        assert svc.tick_count >= 5, "tick() must be called in the main loop"
        assert svc.shutdown_called, "on_shutdown() must be called on exit"

    def test_service_creates_node(self, message_bus_proxy):
        """Service should create a ServiceNode during run."""
        svc = MockService()
        thread = threading.Thread(target=svc.run, daemon=True)
        thread.start()
        thread.join(timeout=5)

        assert svc.node is not None, "Service must create a ServiceNode"


class TestHeartbeatPublishing:
    """Verify that services publish heartbeat messages."""

    def test_heartbeat_published(self, message_bus_proxy):
        """Service should publish health messages to service/health."""
        # Create a subscriber to listen for heartbeats
        from sdes.core.message_bus import Subscriber

        sub = Subscriber("heartbeat-listener", port=TEST_SUB_PORT)
        sub.connect()
        sub.subscribe("service/health")
        time.sleep(0.2)

        # Run the mock service
        svc = MockService("heartbeat-test")
        thread = threading.Thread(target=svc.run, daemon=True)
        thread.start()

        # Collect heartbeat messages
        heartbeats = []
        start = time.time()
        while time.time() - start < 3:
            msg = sub.receive(timeout_ms=500)
            if msg and msg.topic == "service/health":
                heartbeats.append(msg)
                if len(heartbeats) >= 2:
                    break

        thread.join(timeout=2)
        sub.close()

        assert len(heartbeats) >= 1, "At least one heartbeat should be published"
        # First heartbeat should announce RUNNING
        assert heartbeats[0].data["status"] in ("RUNNING", "STOPPING")

    def test_shutdown_heartbeat(self, message_bus_proxy):
        """Service should publish STOPPING status on shutdown."""
        from sdes.core.message_bus import Subscriber

        sub = Subscriber("shutdown-listener", port=TEST_SUB_PORT)
        sub.connect()
        sub.subscribe("service/health")
        time.sleep(0.2)

        svc = MockService("shutdown-test")
        thread = threading.Thread(target=svc.run, daemon=True)
        thread.start()
        thread.join(timeout=5)

        # Collect all messages
        messages = []
        while True:
            msg = sub.receive(timeout_ms=500)
            if msg is None:
                break
            messages.append(msg)

        sub.close()

        # Find the STOPPING message
        stopping_msgs = [m for m in messages if m.data.get("status") == "STOPPING"]
        assert len(stopping_msgs) >= 1, "STOPPING heartbeat should be published on shutdown"
