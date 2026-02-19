"""
Integration Tests — Safety Mechanisms
========================================
Tests DTC definitions, stale message rejection, throttle validation,
and safety speed limits.

Ref: SDES-SA-001 (Safety Analysis), REQ-STR-003, REQ-TYR-003
"""

import time
import pytest
from unittest.mock import MagicMock

from sdes.core.config import ScooterConfig
from sdes.core.models import (
    VehicleState, AlertSeverity, SafetyAlert,
    BatteryStatus, MotorTelemetry, SteeringInput, TyreStatus,
)
from sdes.core.message_bus import Message
from sdes.services.vcu_service import VCUService


@pytest.fixture()
def vcu():
    """Create a VCU instance for safety testing."""
    service = VCUService.__new__(VCUService)
    service.service_name = "test-vcu"
    service.config = ScooterConfig()
    service.node = MagicMock()
    service._running = True
    service.logger = MagicMock()
    service.setup()
    return service


class TestPydanticModels:
    """Validate all Pydantic model constraints."""

    def test_battery_status_soc_range(self):
        """SOC must be between 0-100."""
        bat = BatteryStatus(soc=50.0, pack_voltage=36.0, pack_current=5.0, temperatures=[25.0])
        assert 0 <= bat.soc <= 100

        with pytest.raises(Exception):  # Pydantic ValidationError
            BatteryStatus(soc=150.0, pack_voltage=36.0, pack_current=5.0, temperatures=[25.0])

    def test_battery_fault_detection(self):
        """has_fault should detect any fault flag."""
        bat = BatteryStatus(
            soc=50.0, pack_voltage=36.0, pack_current=5.0,
            temperatures=[25.0], fault_overtemp=True,
        )
        assert bat.has_fault is True

    def test_motor_telemetry_fault_detection(self):
        """Motor fault flags should be detected."""
        motor = MotorTelemetry(rpm=0, phase_current=0, motor_temp=25.0)
        assert motor.has_fault is False

        motor_fault = MotorTelemetry(
            rpm=0, phase_current=0, motor_temp=130.0, fault_over_temp=True,
        )
        assert motor_fault.has_fault is True

    def test_steering_brake_detection(self):
        """any_brake should detect pressed brake lever."""
        no_brake = SteeringInput(throttle_pct=0)
        assert no_brake.any_brake is False

        braking = SteeringInput(throttle_pct=0, brake_left_pct=30.0)
        assert braking.any_brake is True

    def test_safety_alert_model(self):
        """SafetyAlert should accept all required fields."""
        alert = SafetyAlert(
            dtc_code="DTC-BAT-003",
            subsystem="Battery",
            severity=AlertSeverity.CRITICAL,
            description="Battery pack overtemperature",
            action="SAFE_STOP",
        )
        assert alert.severity == AlertSeverity.CRITICAL
        assert alert.active is True


class TestStaleMessageRejection:
    """Verify stale messages are correctly identified."""

    def test_fresh_message_accepted(self):
        """Messages within age limit should not be stale."""
        msg = Message("battery/status", "sdes-bms", {"soc": 80})
        assert not msg.is_stale(max_age_ms=200)

    def test_stale_message_detected(self):
        """Messages older than 200ms should be flagged as stale."""
        msg = Message("battery/status", "sdes-bms", {"soc": 80})
        msg.timestamp = time.time() - 0.5  # 500ms old
        assert msg.is_stale(max_age_ms=200)

    def test_configurable_max_age(self):
        """max_age_ms should be configurable."""
        msg = Message("test", "test", {})
        msg.timestamp = time.time() - 0.3  # 300ms old

        assert not msg.is_stale(max_age_ms=500)  # 500ms limit: fresh
        assert msg.is_stale(max_age_ms=200)       # 200ms limit: stale


class TestSafetySpeedLimits:
    """Test that safety checks apply speed limits correctly."""

    def test_low_tyre_pressure_limits_speed(self, vcu):
        """Critical tyre pressure should apply speed limit (REQ-TYR-003)."""
        vcu.state = VehicleState.DRIVE
        vcu.front_pressure = 20.0  # Below critical (25 PSI)
        vcu.rear_pressure = 52.0

        vcu._run_safety_checks()

        assert vcu.safety_speed_limit is not None
        assert vcu.safety_speed_limit == vcu.config.tyre.critical_speed_limit_kmh
        assert "LOW_TYRE_PRESSURE" in vcu.warnings

    def test_sharp_turn_limits_speed(self, vcu):
        """Sharp steering angle should apply speed limit (REQ-STR-004)."""
        vcu.state = VehicleState.DRIVE
        vcu.steering_angle = 35.0  # Above 30° threshold

        vcu._run_safety_checks()

        assert vcu.safety_speed_limit is not None
        assert vcu.safety_speed_limit == vcu.config.steering.sharp_turn_speed_limit

    def test_low_battery_warning(self, vcu):
        """Low battery should generate warning."""
        vcu.state = VehicleState.DRIVE
        vcu.battery_soc = 10.0  # Below 15% warning threshold

        vcu._run_safety_checks()

        assert "LOW_BATTERY" in vcu.warnings

    def test_critical_battery_warning(self, vcu):
        """Critical battery should generate both warnings."""
        vcu.state = VehicleState.DRIVE
        vcu.battery_soc = 3.0  # Below 5% critical threshold

        vcu._run_safety_checks()

        assert "LOW_BATTERY" in vcu.warnings
        assert "CRITICAL_BATTERY" in vcu.warnings

    def test_fold_interlock(self, vcu):
        """Folded state should generate FOLDED warning."""
        vcu.state = VehicleState.READY
        vcu.is_folded = True

        vcu._run_safety_checks()

        assert "FOLDED" in vcu.warnings

    def test_wheel_slip_warning(self, vcu):
        """Wheel slip should generate traction control warning."""
        vcu.state = VehicleState.DRIVE
        vcu.wheel_slip = True

        vcu._run_safety_checks()

        assert "TRACTION_CONTROL" in vcu.warnings
