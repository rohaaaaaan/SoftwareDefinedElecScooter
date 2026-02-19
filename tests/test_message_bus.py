"""
Integration Tests — Message Bus
=================================
Tests the ZeroMQ pub/sub infrastructure: round-trip messaging,
multi-topic routing, envelope format, and stale message detection.

Ref: SDES-SDD-001 Section 6, REQ-VCU-003
"""

import time
import pytest

from sdes.core.message_bus import Message


class TestPubSubRoundTrip:
    """Verify basic publish → subscribe works through the proxy."""

    def test_single_message(self, publisher, subscriber):
        """Publish a message and receive it through the proxy."""
        subscriber.subscribe("battery/status")
        time.sleep(0.2)  # ZMQ subscription propagation

        publisher.publish("battery/status", {"soc": 75.0})

        msg = subscriber.receive(timeout_ms=2000)
        assert msg is not None, "Message should arrive through proxy"
        assert msg.topic == "battery/status"
        assert msg.data["soc"] == 75.0
        assert msg.source == "test-publisher"

    def test_message_not_received_without_subscription(self, publisher, subscriber):
        """Messages not matching any subscription should not arrive."""
        subscriber.subscribe("motor/telemetry")
        time.sleep(0.2)

        publisher.publish("battery/status", {"soc": 50.0})

        msg = subscriber.receive(timeout_ms=500)
        assert msg is None, "Unsubscribed topic should not be received"


class TestMultiTopicRouting:
    """Verify messages route to correct subscribers."""

    def test_prefix_subscription(self, publisher, subscriber):
        """Subscribe to a prefix and receive all sub-topics."""
        subscriber.subscribe("motor/")
        time.sleep(0.2)

        publisher.publish("motor/telemetry", {"rpm": 400})
        publisher.publish("motor/command", {"torque_nm": 5.0})

        msgs = []
        for _ in range(2):
            m = subscriber.receive(timeout_ms=2000)
            if m:
                msgs.append(m)

        topics = {m.topic for m in msgs}
        assert "motor/telemetry" in topics
        assert "motor/command" in topics


class TestMessageEnvelope:
    """Verify the Message envelope structure."""

    def test_envelope_fields(self, publisher, subscriber):
        """Each message should have topic, timestamp, source, and data."""
        subscriber.subscribe("test/envelope")
        time.sleep(0.2)

        before = time.time()
        publisher.publish("test/envelope", {"key": "value"})
        after = time.time()

        msg = subscriber.receive(timeout_ms=2000)
        assert msg is not None

        # Structural checks
        assert msg.topic == "test/envelope"
        assert msg.source == "test-publisher"
        assert msg.data == {"key": "value"}
        assert before <= msg.timestamp <= after

    def test_json_serialization(self):
        """Message round-trips through JSON correctly."""
        original = Message("battery/status", "sdes-bms", {"soc": 80.0})
        json_str = original.to_json()
        restored = Message.from_json(json_str)

        assert restored.topic == original.topic
        assert restored.source == original.source
        assert restored.data == original.data
        assert abs(restored.timestamp - original.timestamp) < 0.01


class TestStaleMessageDetection:
    """Verify stale message safety mechanism (REQ-VCU-003)."""

    def test_fresh_message_is_not_stale(self):
        """A just-created message should not be stale."""
        msg = Message("test/topic", "test", {"data": 1})
        assert not msg.is_stale(max_age_ms=200)

    def test_old_message_is_stale(self):
        """A message older than max_age_ms should be detected as stale."""
        msg = Message("test/topic", "test", {"data": 1})
        msg.timestamp = time.time() - 1.0  # 1 second old
        assert msg.is_stale(max_age_ms=200)

    def test_age_ms_calculation(self):
        """age_ms should return the correct age in milliseconds."""
        msg = Message("test/topic", "test", {"data": 1})
        time.sleep(0.05)  # 50ms
        assert msg.age_ms() >= 40  # Allow some tolerance
