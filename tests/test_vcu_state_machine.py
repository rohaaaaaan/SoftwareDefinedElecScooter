"""
Integration Tests — VCU State Machine
========================================
Tests the VCU state machine transitions per SDES-SDD-001 Section 7.

State machine:
    OFF → INIT → SELF_TEST → READY ↔ DRIVE ↔ BRAKING
                                  ↕                ↕
                               REGEN            REGEN
                 FAULT ↔ SAFE_STOP

Ref: SDES-SDD-001, REQ-VEH-001 through REQ-VEH-007
"""

import time
import pytest
from unittest.mock import MagicMock, patch

from sdes.core.config import ScooterConfig
from sdes.core.models import VehicleState, DriveMode
from sdes.services.vcu_service import VCUService


@pytest.fixture()
def vcu():
    """Create a VCU service instance for unit-style testing.

    We patch the run() lifecycle and manually call the methods
    we want to test (state machine, safety checks).
    """
    service = VCUService.__new__(VCUService)

    # Manually init base attributes
    service.service_name = "test-vcu"
    service.config = ScooterConfig()
    service.node = MagicMock()
    service._running = True
    service.logger = MagicMock()

    # Call VCU-specific setup
    service.setup()
    return service


class TestInitToReady:
    """Test boot sequence: INIT → SELF_TEST → READY."""

    def test_initial_state_is_init(self, vcu):
        """VCU should start in INIT state."""
        assert vcu.state == VehicleState.INIT

    def test_init_transitions_to_self_test(self, vcu):
        """After startup delay, VCU transitions to SELF_TEST."""
        vcu._startup_delay = 0  # No wait for test
        vcu.state_entry_time = time.time() - 1  # Already past delay
        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.SELF_TEST

    def test_self_test_passes_to_ready(self, vcu):
        """With nominal values, self-test should pass → READY."""
        vcu.state = VehicleState.SELF_TEST
        vcu.state_entry_time = time.time()

        # Set nominal sensor values
        vcu.battery_soc = 80.0
        vcu.battery_voltage = 38.0
        vcu.battery_temp = 25.0
        vcu.motor_temp = 30.0
        vcu.throttle_pct = 0.0
        vcu.brake_left = 0.0
        vcu.brake_right = 0.0
        vcu.is_folded = False
        vcu.throttle_valid = True

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.READY

    def test_self_test_fails_on_low_soc(self, vcu):
        """Self-test should fail if SOC ≤ 5%."""
        vcu.state = VehicleState.SELF_TEST
        vcu.state_entry_time = time.time() - 10  # Past timeout

        vcu.battery_soc = 3.0  # Below threshold
        vcu.battery_voltage = 31.0
        vcu.battery_temp = 25.0
        vcu.motor_temp = 30.0
        vcu.throttle_pct = 0.0
        vcu.brake_left = 0.0
        vcu.brake_right = 0.0
        vcu.is_folded = False
        vcu.throttle_valid = True

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.FAULT


class TestReadyToDrive:
    """Test READY → DRIVE transition."""

    def test_throttle_triggers_drive(self, vcu):
        """Throttle > 5% with no brakes → DRIVE."""
        vcu.state = VehicleState.READY
        vcu.state_entry_time = time.time()

        vcu.throttle_pct = 20.0
        vcu.brake_left = 0.0
        vcu.brake_right = 0.0
        vcu.is_folded = False

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.DRIVE

    def test_folded_blocks_drive(self, vcu):
        """Throttle with fold sensor active should NOT go to DRIVE."""
        vcu.state = VehicleState.READY
        vcu.state_entry_time = time.time()

        vcu.throttle_pct = 20.0
        vcu.brake_left = 0.0
        vcu.brake_right = 0.0
        vcu.is_folded = True

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.READY  # Blocked

    def test_brake_blocks_drive(self, vcu):
        """Throttle with brake applied should NOT go to DRIVE."""
        vcu.state = VehicleState.READY
        vcu.state_entry_time = time.time()

        vcu.throttle_pct = 20.0
        vcu.brake_left = 30.0  # Brake pressed
        vcu.brake_right = 0.0
        vcu.is_folded = False

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.READY  # Blocked


class TestDriveToBraking:
    """Test DRIVE → BRAKING transition."""

    def test_brake_triggers_braking(self, vcu):
        """Brake lever > 10% while driving → BRAKING."""
        vcu.state = VehicleState.DRIVE
        vcu.state_entry_time = time.time()

        vcu.brake_left = 30.0
        vcu.brake_right = 0.0
        vcu.throttle_pct = 0.0
        vcu.vehicle_speed = 20.0

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.BRAKING

    def test_coast_triggers_regen(self, vcu):
        """Release throttle while moving → REGEN."""
        vcu.state = VehicleState.DRIVE
        vcu.state_entry_time = time.time()

        vcu.throttle_pct = 0.0
        vcu.brake_left = 0.0
        vcu.brake_right = 0.0
        vcu.vehicle_speed = 15.0

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.REGEN

    def test_stopped_returns_to_ready(self, vcu):
        """Speed < 0.5 with no throttle → back to READY."""
        vcu.state = VehicleState.DRIVE
        vcu.state_entry_time = time.time()

        vcu.throttle_pct = 0.0
        vcu.brake_left = 0.0
        vcu.brake_right = 0.0
        vcu.vehicle_speed = 0.2

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.READY


class TestFaultTransitions:
    """Test fault and safe-stop transitions."""

    def test_critical_dtc_triggers_safe_stop(self, vcu):
        """Critical DTCs (short circuit, overtemp) should → SAFE_STOP."""
        vcu.state = VehicleState.FAULT
        vcu.state_entry_time = time.time()

        vcu.active_dtcs = ["DTC-BAT-005-short-circuit"]

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.SAFE_STOP

    def test_cleared_faults_return_to_ready(self, vcu):
        """If all DTCs clear in FAULT state → READY."""
        vcu.state = VehicleState.FAULT
        vcu.state_entry_time = time.time()

        vcu.active_dtcs = []  # All cleared

        vcu._run_state_machine(0.02)
        assert vcu.state == VehicleState.READY

    def test_battery_fault_triggers_fault_state(self, vcu):
        """Battery fault flag should transition to FAULT."""
        vcu.state = VehicleState.DRIVE
        vcu.state_entry_time = time.time()
        vcu.battery_fault = True
        vcu.motor_fault = False

        vcu._run_safety_checks()
        assert vcu.state == VehicleState.FAULT

    def test_motor_fault_triggers_fault_state(self, vcu):
        """Motor fault flag should transition to FAULT."""
        vcu.state = VehicleState.DRIVE
        vcu.state_entry_time = time.time()
        vcu.battery_fault = False
        vcu.motor_fault = True

        vcu._run_safety_checks()
        assert vcu.state == VehicleState.FAULT
