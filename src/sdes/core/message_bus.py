"""
SDES Message Bus — ZeroMQ PUB/SUB Communication
=================================================
This module implements the inter-service communication layer.
All SDES services use this bus to publish and subscribe to topics.

Architecture:
    - Uses ZeroMQ XPUB/XSUB proxy pattern for many-to-many communication
    - Publishers connect to the XSUB frontend (port 5555)
    - Subscribers connect to the XPUB backend (port 5556)
    - The proxy runs in a dedicated thread, forwarding all messages

Topic convention:
    "battery/status"     — BMS publishes SOC, voltage, current, temp
    "motor/telemetry"    — ESC publishes RPM, current, temp
    "motor/command"      — VCU publishes torque requests
    "steering/input"     — Steering publishes throttle, brake, angle
    "brake/command"      — VCU publishes regen commands
    "tyre/status"        — Tyre service publishes speed, pressure
    "suspension/status"  — Suspension publishes ride height, vibration
    "vehicle/state"      — VCU publishes state machine transitions
    "ipc/display"        — VCU publishes aggregated dashboard data
    "ipc/input"          — IPC publishes mode button events
    "safety/alert"       — Safety manager publishes faults/DTCs

Message format (JSON):
    {
        "topic": "battery/status",
        "timestamp": 1708099200.123,
        "source": "sdes-bms",
        "data": { ... }
    }

Refs: REQ-VCU-003 (ZeroMQ PUB/SUB, JSON with timestamp)
"""

import json
import time
import logging
import threading
from typing import Callable, Any

import zmq

logger = logging.getLogger("sdes.message_bus")


# =============================================================================
# Message Envelope
# =============================================================================

class Message:
    """Standard SDES message envelope.
    
    Every message on the bus is wrapped in this envelope to ensure
    consistent format, traceability, and stale message detection.
    """

    def __init__(self, topic: str, source: str, data: dict):
        self.topic = topic
        self.timestamp = time.time()
        self.source = source
        self.data = data

    def to_json(self) -> str:
        return json.dumps({
            "topic": self.topic,
            "timestamp": self.timestamp,
            "source": self.source,
            "data": self.data,
        })

    @classmethod
    def from_json(cls, raw: str) -> "Message":
        obj = json.loads(raw)
        msg = cls(
            topic=obj["topic"],
            source=obj["source"],
            data=obj["data"],
        )
        msg.timestamp = obj["timestamp"]
        return msg

    def age_ms(self) -> float:
        """How old is this message in milliseconds."""
        return (time.time() - self.timestamp) * 1000

    def is_stale(self, max_age_ms: float = 200.0) -> bool:
        """Check if message is too old to use for control decisions.
        
        Ref: Safety mechanism — reject stale messages (>200ms default)
        """
        return self.age_ms() > max_age_ms

    def __repr__(self) -> str:
        return f"Message(topic={self.topic}, source={self.source}, age={self.age_ms():.1f}ms)"


# =============================================================================
# Message Bus Proxy (Broker)
# =============================================================================

class MessageBusProxy:
    """XPUB/XSUB proxy that acts as the central message broker.
    
    This runs as a standalone process or thread. All publishers connect
    to the XSUB frontend, all subscribers connect to the XPUB backend.
    The proxy forwards messages between them.
    
    Why XPUB/XSUB instead of direct PUB/SUB?
    - Avoids the "slow joiner" problem
    - Allows dynamic discovery (services don't need to know each other)
    - Single point for monitoring and logging
    - This is the pattern used in real SDV middleware (like SOME/IP-SD)
    """

    def __init__(self, frontend_port: int = 5555, backend_port: int = 5556):
        self.frontend_port = frontend_port
        self.backend_port = backend_port
        self._context = zmq.Context()
        self._thread: threading.Thread | None = None
        self._running = False

    def start(self):
        """Start the proxy in a background thread."""
        self._running = True
        self._thread = threading.Thread(
            target=self._run_proxy,
            daemon=True,
            name="sdes-message-bus-proxy",
        )
        self._thread.start()
        logger.info(
            f"Message bus proxy started "
            f"(frontend=tcp://*:{self.frontend_port}, "
            f"backend=tcp://*:{self.backend_port})"
        )

    def _run_proxy(self):
        """Run the XPUB/XSUB proxy (blocking)."""
        # Frontend: where publishers send TO
        frontend = self._context.socket(zmq.XSUB)
        frontend.bind(f"tcp://*:{self.frontend_port}")

        # Backend: where subscribers receive FROM
        backend = self._context.socket(zmq.XPUB)
        backend.bind(f"tcp://*:{self.backend_port}")

        logger.info("Message bus proxy forwarding messages...")
        try:
            zmq.proxy(frontend, backend)
        except zmq.ContextTerminated:
            logger.info("Message bus proxy shutting down.")
        finally:
            frontend.close()
            backend.close()

    def stop(self):
        """Stop the proxy by terminating the ZMQ context."""
        self._running = False
        self._context.term()
        if self._thread:
            self._thread.join(timeout=2.0)
        logger.info("Message bus proxy stopped.")


# =============================================================================
# Publisher — Used by each service to send messages
# =============================================================================

class Publisher:
    """Publish messages to the SDES message bus.
    
    Usage:
        pub = Publisher("sdes-bms", port=5555)
        pub.connect()
        pub.publish("battery/status", {"soc": 72.5, "voltage": 38.4})
    """

    def __init__(self, service_name: str, host: str = "127.0.0.1", port: int = 5555):
        self.service_name = service_name
        self.host = host
        self.port = port
        self._context = zmq.Context()
        self._socket: zmq.Socket | None = None

    def connect(self):
        """Connect to the message bus proxy frontend (XSUB)."""
        self._socket = self._context.socket(zmq.PUB)
        self._socket.connect(f"tcp://{self.host}:{self.port}")
        # Small delay to allow connection to establish (slow joiner mitigation)
        time.sleep(0.1)
        logger.info(f"[{self.service_name}] Publisher connected to tcp://{self.host}:{self.port}")

    def publish(self, topic: str, data: dict):
        """Publish a message to a topic.
        
        Args:
            topic: Message topic (e.g., "battery/status")
            data: Message payload as dict
        """
        if not self._socket:
            raise RuntimeError("Publisher not connected. Call connect() first.")

        msg = Message(topic=topic, source=self.service_name, data=data)
        # ZeroMQ topic filtering: prefix the raw bytes with the topic
        # so subscribers can filter by topic prefix
        self._socket.send_multipart([
            topic.encode("utf-8"),
            msg.to_json().encode("utf-8"),
        ])
        logger.debug(f"[{self.service_name}] PUB {topic}: {data}")

    def close(self):
        """Close the publisher socket."""
        if self._socket:
            self._socket.close()
        self._context.term()
        logger.info(f"[{self.service_name}] Publisher closed.")


# =============================================================================
# Subscriber — Used by each service to receive messages
# =============================================================================

class Subscriber:
    """Subscribe to topics on the SDES message bus.
    
    Usage:
        sub = Subscriber("sdes-vcu", port=5556)
        sub.connect()
        sub.subscribe("battery/status")
        sub.subscribe("motor/telemetry")
        
        # Blocking receive
        msg = sub.receive()
        
        # Or with callback
        sub.on_message("battery/status", handle_battery)
        sub.listen()  # blocking loop
    """

    def __init__(self, service_name: str, host: str = "127.0.0.1", port: int = 5556):
        self.service_name = service_name
        self.host = host
        self.port = port
        self._context = zmq.Context()
        self._socket: zmq.Socket | None = None
        self._callbacks: dict[str, list[Callable]] = {}
        self._running = False

    def connect(self):
        """Connect to the message bus proxy backend (XPUB)."""
        self._socket = self._context.socket(zmq.SUB)
        self._socket.connect(f"tcp://{self.host}:{self.port}")
        logger.info(f"[{self.service_name}] Subscriber connected to tcp://{self.host}:{self.port}")

    def subscribe(self, topic: str):
        """Subscribe to a topic (prefix matching).
        
        Args:
            topic: Topic to subscribe to. Use "" for all topics.
        """
        if not self._socket:
            raise RuntimeError("Subscriber not connected. Call connect() first.")
        self._socket.subscribe(topic.encode("utf-8"))
        logger.info(f"[{self.service_name}] Subscribed to '{topic}'")

    def receive(self, timeout_ms: int = 1000) -> Message | None:
        """Receive a single message (with timeout).
        
        Args:
            timeout_ms: How long to wait for a message (milliseconds).
            
        Returns:
            Message object or None if timeout.
        """
        if not self._socket:
            raise RuntimeError("Subscriber not connected.")

        self._socket.setsockopt(zmq.RCVTIMEO, timeout_ms)
        try:
            topic_bytes, msg_bytes = self._socket.recv_multipart()
            msg = Message.from_json(msg_bytes.decode("utf-8"))

            # Stale message detection (safety mechanism)
            if msg.is_stale():
                logger.warning(
                    f"[{self.service_name}] STALE message rejected: "
                    f"{msg.topic} age={msg.age_ms():.1f}ms"
                )
                return None

            return msg
        except zmq.Again:
            return None  # Timeout, no message available

    def on_message(self, topic: str, callback: Callable[[Message], None]):
        """Register a callback for a specific topic.
        
        Args:
            topic: Topic to listen for.
            callback: Function(msg: Message) called when message arrives.
        """
        if topic not in self._callbacks:
            self._callbacks[topic] = []
        self._callbacks[topic].append(callback)
        self.subscribe(topic)

    def listen(self, tick_callback: Callable | None = None):
        """Start the message listening loop (blocking).
        
        This is the main loop for a service. It receives messages
        and dispatches them to registered callbacks.
        
        Args:
            tick_callback: Optional function called every loop iteration
                          (useful for periodic tasks like simulation updates).
        """
        self._running = True
        logger.info(f"[{self.service_name}] Listening for messages...")

        while self._running:
            msg = self.receive(timeout_ms=100)

            if msg:
                # Dispatch to matching callbacks
                for topic_prefix, callbacks in self._callbacks.items():
                    if msg.topic.startswith(topic_prefix):
                        for cb in callbacks:
                            try:
                                cb(msg)
                            except Exception as e:
                                logger.error(
                                    f"[{self.service_name}] Callback error "
                                    f"for {msg.topic}: {e}"
                                )

            # Call tick callback (for periodic work)
            if tick_callback:
                try:
                    tick_callback()
                except Exception as e:
                    logger.error(f"[{self.service_name}] Tick callback error: {e}")

    def stop(self):
        """Stop the listening loop."""
        self._running = False

    def close(self):
        """Close the subscriber socket."""
        self._running = False
        if self._socket:
            self._socket.close()
        self._context.term()
        logger.info(f"[{self.service_name}] Subscriber closed.")


# =============================================================================
# Convenience: Combined Pub/Sub Service Node
# =============================================================================

class ServiceNode:
    """A combined publisher + subscriber for a single SDES service.
    
    This is the base class pattern for all SDES services. Each service
    creates a ServiceNode that can both publish and subscribe.
    
    Usage:
        node = ServiceNode("sdes-bms")
        node.connect()
        node.subscribe("motor/command")
        node.on_message("motor/command", self.handle_motor_cmd)
        node.publish("battery/status", {"soc": 72.5})
    """

    def __init__(
        self,
        service_name: str,
        host: str = "127.0.0.1",
        pub_port: int = 5555,
        sub_port: int = 5556,
    ):
        self.service_name = service_name
        self.publisher = Publisher(service_name, host, pub_port)
        self.subscriber = Subscriber(service_name, host, sub_port)

    def connect(self):
        """Connect both publisher and subscriber."""
        self.publisher.connect()
        self.subscriber.connect()
        logger.info(f"[{self.service_name}] Service node connected.")

    def publish(self, topic: str, data: dict):
        """Publish a message."""
        self.publisher.publish(topic, data)

    def subscribe(self, topic: str):
        """Subscribe to a topic."""
        self.subscriber.subscribe(topic)

    def on_message(self, topic: str, callback: Callable[[Message], None]):
        """Register a message callback."""
        self.subscriber.on_message(topic, callback)

    def listen(self, tick_callback: Callable | None = None):
        """Start listening (blocking)."""
        self.subscriber.listen(tick_callback)

    def stop(self):
        """Stop listening."""
        self.subscriber.stop()

    def close(self):
        """Close all connections."""
        self.publisher.close()
        self.subscriber.close()
        logger.info(f"[{self.service_name}] Service node closed.")


# =============================================================================
# Standalone proxy runner
# =============================================================================

def run_proxy():
    """Run the message bus proxy as a standalone process.
    
    This would be started as: python -m sdes.core.message_bus
    Or via systemd: sdes-bus.service
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )
    proxy = MessageBusProxy()
    proxy.start()

    logger.info("SDES Message Bus running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Shutting down message bus...")
        proxy.stop()


if __name__ == "__main__":
    run_proxy()
