"""
SDES Integration Test Fixtures
================================
Shared pytest fixtures for spinning up the ZeroMQ message bus proxy,
creating service nodes, and loading config in a test environment.
"""

import time
import pytest

from sdes.core.config import ScooterConfig
from sdes.core.message_bus import MessageBusProxy, ServiceNode, Message


# Use non-standard ports to avoid clashing with a running SDES instance
TEST_PUB_PORT = 15555
TEST_SUB_PORT = 15556


@pytest.fixture(scope="session")
def config():
    """Load default config (no YAML file needed — uses Pydantic defaults)."""
    return ScooterConfig()


@pytest.fixture(scope="session")
def message_bus_proxy():
    """Start a ZeroMQ XPUB/XSUB proxy for the test session."""
    proxy = MessageBusProxy(
        frontend_port=TEST_PUB_PORT,
        backend_port=TEST_SUB_PORT,
    )
    proxy.start()
    time.sleep(0.3)  # Let the proxy bind sockets
    yield proxy
    proxy.stop()


@pytest.fixture()
def publisher(message_bus_proxy):
    """Create a connected publisher for tests."""
    from sdes.core.message_bus import Publisher
    pub = Publisher("test-publisher", port=TEST_PUB_PORT)
    pub.connect()
    time.sleep(0.1)  # Let ZMQ connect
    yield pub
    pub.close()


@pytest.fixture()
def subscriber(message_bus_proxy):
    """Create a connected subscriber for tests."""
    from sdes.core.message_bus import Subscriber
    sub = Subscriber("test-subscriber", port=TEST_SUB_PORT)
    sub.connect()
    time.sleep(0.1)
    yield sub
    sub.close()


@pytest.fixture()
def service_node(message_bus_proxy):
    """Create a connected ServiceNode for tests."""
    node = ServiceNode(
        service_name="test-node",
        pub_port=TEST_PUB_PORT,
        sub_port=TEST_SUB_PORT,
    )
    node.connect()
    time.sleep(0.1)
    yield node
    node.close()
