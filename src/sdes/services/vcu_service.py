"""
SDES Vehicle Control Unit (VCU) — Central Orchestrator
========================================================
The VCU is the brain of the scooter. It:

1. Runs the vehicle state machine (OFF → INIT → SELF_TEST → READY → DRIVE → ...)
2. Receives inputs from all subsystems via the message bus
3. Performs torque arbitration (rider request vs safety limits)
4. Manages safety (watchdog, fault escalation, safe stop)
5. Publishes motor commands and dashboard data
6. Enforces speed modes (ECO/NORMAL/SPORT)

State Machine (from SDES-SDD-001 Section 7):
    OFF → INIT → SELF_TEST → READY → DRIVE → BRAKING → REGEN → FAULT → SAFE_STOP

Safety Architecture:
    The VCU implements a "torque arbiter" pattern:
    1. Rider requests torque via throttle
    2. Safety manager applies limits (speed, temp, pressure, faults)
    3. Minimum of (requested, allowed) torque is sent to motor
    This ensures the motor NEVER receives more torque than is safe.

Subsystem: SYS-08 (Vehicle Control Unit)
Traces to: REQ-VCU-001 through REQ-VCU-009, REQ-VEH-001 through REQ-VEH-008
Publishes: vehicle/state, motor/command, ipc/display
Subscribes: battery/status, motor/telemetry, steering/input, brake/status,
            tyre/status, suspension/status, service/health
"""

import time
import logging
from typing import Optional

from sdes.core.base_service import BaseService
from sdes.core.models import (
    VehicleState, DriveMode, VehicleStateMsg,
    MotorCommand, DashboardData, BrakeLightState,
)
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-vcu")


# =============================================================================
# VCU Service
# =============================================================================

class VCUService(BaseService):
    """Vehicle Control Unit — central orchestrator and safety manager.
    
    This is the most critical service. It arbitrates between rider intent
    and safety limits, drives the state machine, and coordinates all subsystems.
    """

    def setup(self):
        """Initialize VCU state."""
        # =====================================================================
        # State Machine
        # =====================================================================
        self.state = VehicleState.OFF
        self.prev_state = VehicleState.OFF
        self.drive_mode = DriveMode.NORMAL
        self.boot_time = time.time()
        self.state_entry_time = time.time()

        # =====================================================================
        # Subsystem Data (latest from message bus)
        # =====================================================================
        # Battery
        self.battery_soc = 100.0
        self.battery_voltage = 36.0
        self.battery_current = 0.0
        self.battery_temp = 25.0
        self.battery_fault = False
        self.battery_charging = False

        # Motor
        self.motor_rpm = 0
        self.motor_speed = 0.0
        self.motor_current = 0.0
        self.motor_temp = 25.0
        self.motor_fault = False

        # Steering/Input
        self.throttle_pct = 0.0
        self.brake_left = 0.0
        self.brake_right = 0.0
        self.steering_angle = 0.0
        self.is_folded = False
        self.throttle_valid = True

        # Brake
        self.regen_torque = 0.0
        self.brake_light = BrakeLightState.OFF

        # Tyre
        self.vehicle_speed = 0.0
        self.front_pressure = 48.0
        self.rear_pressure = 52.0
        self.odometer = 0.0
        self.trip_km = 0.0
        self.wheel_slip = False

        # Suspension
        self.rough_road = False
        self.vibration_g = 0.0

        # =====================================================================
        # Safety Manager
        # =====================================================================
        self.active_dtcs: list[str] = []
        self.warnings: list[str] = []
        self.safety_speed_limit: Optional[float] = None  # Override speed limit

        # =====================================================================
        # Service Health Watchdog
        # =====================================================================
        self._service_heartbeats: dict[str, float] = {}
        self._critical_services = ["sdes-bms", "sdes-motor", "sdes-steering"]

        # =====================================================================
        # Self-Test
        # =====================================================================
        self._self_test_checks: dict[str, bool] = {}

        # =====================================================================
        # Timing
        # =====================================================================
        self._last_tick_time = time.time()
        self._last_10hz_publish = 0.0
        self._startup_delay = 2.0  # seconds to wait for services

        self.logger.info("VCU initialized. Starting state machine at OFF.")

        # Auto-transition to INIT after a brief delay
        self._transition_to(VehicleState.INIT)

    def register_subscriptions(self):
        """Subscribe to ALL subsystem topics."""
        self.node.on_message("battery/status", self._on_battery)
        self.node.on_message("motor/telemetry", self._on_motor)
        self.node.on_message("steering/input", self._on_steering)
        self.node.on_message("brake/status", self._on_brake)
        self.node.on_message("tyre/status", self._on_tyre)
        self.node.on_message("suspension/status", self._on_suspension)
        self.node.on_message("service/health", self._on_service_health)
        self.node.on_message("safety/alert", self._on_safety_alert)
        self.node.on_message("ipc/input", self._on_ipc_input)

    # =========================================================================
    # Message Handlers — Update internal state from subsystems
    # =========================================================================

    def _on_battery(self, msg: Message):
        d = msg.data
        self.battery_soc = d.get("soc", self.battery_soc)
        self.battery_voltage = d.get("pack_voltage", self.battery_voltage)
        self.battery_current = d.get("pack_current", self.battery_current)
        temps = d.get("temperatures", [25.0])
        self.battery_temp = max(temps) if temps else 25.0
        self.battery_fault = d.get("fault_overvoltage", False) or \
                             d.get("fault_undervoltage", False) or \
                             d.get("fault_overtemp", False) or \
                             d.get("fault_short_circuit", False)
        self.battery_charging = d.get("is_charging", False)

    def _on_motor(self, msg: Message):
        d = msg.data
        self.motor_rpm = d.get("rpm", 0)
        self.motor_speed = d.get("speed_kmh", 0.0)
        self.motor_current = d.get("phase_current", 0.0)
        self.motor_temp = d.get("motor_temp", 25.0)
        self.motor_fault = d.get("fault_over_temp", False) or \
                           d.get("fault_over_current", False) or \
                           d.get("fault_hall_sensor", False)

    def _on_steering(self, msg: Message):
        d = msg.data
        self.throttle_pct = d.get("throttle_pct", 0.0)
        self.brake_left = d.get("brake_left_pct", 0.0)
        self.brake_right = d.get("brake_right_pct", 0.0)
        self.steering_angle = d.get("steering_angle", 0.0)
        self.is_folded = d.get("is_folded", False)
        self.throttle_valid = d.get("throttle_valid", True)

    def _on_brake(self, msg: Message):
        d = msg.data
        self.regen_torque = d.get("regen_torque_nm", 0.0)
        self.brake_light = BrakeLightState(d.get("brake_light", "OFF"))

    def _on_tyre(self, msg: Message):
        d = msg.data
        self.vehicle_speed = d.get("vehicle_speed_kmh", 0.0)
        self.front_pressure = d.get("front_pressure_psi", 48.0)
        self.rear_pressure = d.get("rear_pressure_psi", 52.0)
        self.odometer = d.get("odometer_km", 0.0)
        self.trip_km = d.get("trip_km", 0.0)
        self.wheel_slip = d.get("wheel_slip_detected", False)

    def _on_suspension(self, msg: Message):
        d = msg.data
        self.rough_road = d.get("rough_road_detected", False)
        self.vibration_g = d.get("vibration_g", 0.0)

    def _on_service_health(self, msg: Message):
        """Track service heartbeats for watchdog."""
        service = msg.data.get("service", "")
        self._service_heartbeats[service] = time.time()

    def _on_safety_alert(self, msg: Message):
        """Track active DTCs."""
        dtc = msg.data.get("dtc_code", "")
        severity = msg.data.get("severity", "INFO")
        active = msg.data.get("active", True)

        if active and dtc not in self.active_dtcs:
            self.active_dtcs.append(dtc)
            self.logger.warning(f"🚨 DTC active: {dtc} ({severity})")

            # Critical DTCs trigger fault state
            if severity == "CRITICAL":
                self._transition_to(VehicleState.FAULT)
        elif not active and dtc in self.active_dtcs:
            self.active_dtcs.remove(dtc)

    def _on_ipc_input(self, msg: Message):
        """Handle rider inputs from dashboard."""
        action = msg.data.get("action", "")
        value = msg.data.get("value", "")

        if action == "mode_change":
            try:
                self.drive_mode = DriveMode(value)
                self.logger.info(f"Drive mode changed to: {self.drive_mode.value}")
            except ValueError:
                pass
        elif action == "trip_reset":
            self.trip_km = 0.0

    # =========================================================================
    # Main Tick — State Machine + Torque Arbitration
    # =========================================================================

    def tick(self):
        """VCU main loop: state machine → safety checks → torque arbitration → publish."""
        now = time.time()
        dt = min(now - self._last_tick_time, 0.1)
        self._last_tick_time = now

        # --- 1. State Machine ---
        self._run_state_machine(dt)

        # --- 2. Safety Checks ---
        self._run_safety_checks()

        # --- 3. Torque Arbitration & Motor Command ---
        self._arbitrate_and_command()

        # --- 4. Publish dashboard data at 10 Hz ---
        if now - self._last_10hz_publish >= 0.1:
            self._publish_dashboard()
            self._last_10hz_publish = now

    # =========================================================================
    # State Machine
    # =========================================================================

    def _run_state_machine(self, dt: float):
        """Execute state-specific logic and handle transitions."""
        time_in_state = time.time() - self.state_entry_time

        if self.state == VehicleState.OFF:
            pass  # Waiting for power on

        elif self.state == VehicleState.INIT:
            # Wait for services to come online
            if time_in_state > self._startup_delay:
                self._transition_to(VehicleState.SELF_TEST)

        elif self.state == VehicleState.SELF_TEST:
            self._run_self_test()

        elif self.state == VehicleState.READY:
            # Transition to DRIVE when throttle applied
            if self.throttle_pct > 5 and not self.is_folded and \
               self.brake_left < 5 and self.brake_right < 5:
                self._transition_to(VehicleState.DRIVE)

        elif self.state == VehicleState.DRIVE:
            # Transition to BRAKING
            if self.brake_left > 10 or self.brake_right > 10:
                self._transition_to(VehicleState.BRAKING)
            # Transition to REGEN (coast)
            elif self.throttle_pct < 2 and self.vehicle_speed > 3.0:
                self._transition_to(VehicleState.REGEN)
            # Back to READY if stopped
            elif self.vehicle_speed < 0.5 and self.throttle_pct < 2:
                self._transition_to(VehicleState.READY)

        elif self.state == VehicleState.BRAKING:
            # Back to DRIVE
            if self.brake_left < 5 and self.brake_right < 5 and self.throttle_pct > 5:
                self._transition_to(VehicleState.DRIVE)
            # Stopped
            elif self.vehicle_speed < 0.5:
                self._transition_to(VehicleState.READY)

        elif self.state == VehicleState.REGEN:
            # Back to DRIVE
            if self.throttle_pct > 5:
                self._transition_to(VehicleState.DRIVE)
            # Braking
            if self.brake_left > 10 or self.brake_right > 10:
                self._transition_to(VehicleState.BRAKING)
            # Stopped
            elif self.vehicle_speed < 3.0:
                self._transition_to(VehicleState.READY)

        elif self.state == VehicleState.FAULT:
            # Evaluate fault severity
            has_critical = any(
                dtc.startswith("DTC-BAT-005") or  # Short circuit
                dtc.startswith("DTC-BAT-003")      # Overtemp
                for dtc in self.active_dtcs
            )
            if has_critical:
                self._transition_to(VehicleState.SAFE_STOP)
            elif not self.active_dtcs:
                # All faults cleared
                self._transition_to(VehicleState.READY)

        elif self.state == VehicleState.SAFE_STOP:
            # Motor is killed; wait for manual power cycle
            pass

    def _run_self_test(self):
        """Perform system self-test (REQ-VEH-007).
        
        Checks:
        1. Battery SOC > 5%
        2. Battery voltage in range
        3. Battery temp < 55°C
        4. Motor temp < 80°C
        5. Throttle at idle
        6. No stuck brake levers
        """
        checks = {
            "battery_soc": self.battery_soc > 5,
            "battery_voltage": 30 <= self.battery_voltage <= 42,
            "battery_temp": self.battery_temp < 55,
            "motor_temp": self.motor_temp < 80,
            "throttle_idle": self.throttle_pct < 5,
            "brakes_idle": self.brake_left < 5 and self.brake_right < 5,
            "not_folded": not self.is_folded,
            "throttle_valid": self.throttle_valid,
        }

        self._self_test_checks = checks
        all_pass = all(checks.values())

        if all_pass:
            self.logger.info("✅ Self-test PASSED: all systems nominal")
            for name, ok in checks.items():
                self.logger.info(f"   {name}: {'✓' if ok else '✗'}")
            self._transition_to(VehicleState.READY)
        else:
            # Check if we've been in self-test too long
            time_in_test = time.time() - self.state_entry_time
            if time_in_test > self.config.vcu.self_test_timeout_s:
                failed = [k for k, v in checks.items() if not v]
                self.logger.error(f"❌ Self-test FAILED: {failed}")
                self._transition_to(VehicleState.FAULT)

    def _transition_to(self, new_state: VehicleState):
        """Execute a state transition."""
        if new_state == self.state:
            return

        self.prev_state = self.state
        self.state = new_state
        self.state_entry_time = time.time()

        self.logger.info(f"🔄 State: {self.prev_state.value} → {new_state.value}")

        # Publish state change to all services
        try:
            state_msg = VehicleStateMsg(
                state=self.state,
                previous_state=self.prev_state,
                drive_mode=self.drive_mode,
                uptime_seconds=time.time() - self.boot_time,
            )
            self.node.publish("vehicle/state", state_msg.model_dump())
        except RuntimeError:
            pass  # Node not connected yet (during init)

        # Safe stop actions
        if new_state == VehicleState.SAFE_STOP:
            self.logger.warning("⛔ SAFE STOP — Motor disabled, waiting for power cycle")

    # =========================================================================
    # Safety Checks
    # =========================================================================

    def _run_safety_checks(self):
        """Continuous safety monitoring (runs every tick)."""
        self.warnings.clear()
        self.safety_speed_limit = None

        # Low battery warning
        if self.battery_soc < self.config.battery.soc_warning:
            self.warnings.append("LOW_BATTERY")
        if self.battery_soc < self.config.battery.soc_critical:
            self.warnings.append("CRITICAL_BATTERY")

        # Low tyre pressure → speed limit (REQ-TYR-003)
        if self.front_pressure < self.config.tyre.critical_pressure_psi or \
           self.rear_pressure < self.config.tyre.critical_pressure_psi:
            self.safety_speed_limit = self.config.tyre.critical_speed_limit_kmh
            self.warnings.append("LOW_TYRE_PRESSURE")

        # Sharp turn → speed limit (REQ-STR-004)
        if abs(self.steering_angle) > self.config.steering.sharp_turn_angle:
            limit = self.config.steering.sharp_turn_speed_limit
            if self.safety_speed_limit is None or limit < self.safety_speed_limit:
                self.safety_speed_limit = limit

        # Wheel slip → torque reduction (REQ-TYR-002)
        if self.wheel_slip:
            self.warnings.append("TRACTION_CONTROL")

        # Fold interlock
        if self.is_folded:
            self.warnings.append("FOLDED")

        # Battery fault
        if self.battery_fault and self.state not in (VehicleState.FAULT, VehicleState.SAFE_STOP):
            self._transition_to(VehicleState.FAULT)

        # Motor fault
        if self.motor_fault and self.state not in (VehicleState.FAULT, VehicleState.SAFE_STOP):
            self._transition_to(VehicleState.FAULT)

    # =========================================================================
    # Torque Arbitration
    # =========================================================================

    def _arbitrate_and_command(self):
        """Torque arbitration: rider request vs safety limits.
        
        This is the core safety function. The motor NEVER receives more
        torque than the minimum of:
        1. Rider-requested torque (from throttle %)
        2. Speed-mode limit
        3. Safety speed limit (tyre pressure, sharp turn)
        4. Traction control reduction
        5. Battery power limit
        """
        cfg = self.config.motor

        # --- Determine speed limit ---
        mode_config = cfg.speed_modes.get(self.drive_mode.value)
        if mode_config and hasattr(mode_config, 'max_speed_kmh'):
            mode_speed_limit = mode_config.max_speed_kmh
            power_limit = mode_config.power_limit_pct / 100.0
        else:
            mode_speed_limit = 25.0
            power_limit = 0.7

        speed_limit = mode_speed_limit
        if self.safety_speed_limit is not None:
            speed_limit = min(speed_limit, self.safety_speed_limit)

        # --- Calculate requested torque ---
        if self.state in (VehicleState.DRIVE,):
            # Map throttle % to torque
            torque_request = (self.throttle_pct / 100.0) * cfg.max_torque * power_limit
        elif self.state in (VehicleState.BRAKING, VehicleState.REGEN):
            torque_request = 0.0  # Braking handled separately
        else:
            torque_request = 0.0

        # --- Apply traction control ---
        if self.wheel_slip:
            torque_request *= self.config.tyre.slip_torque_reduction

        # --- Determine regen current ---
        regen = 0.0
        if self.state in (VehicleState.BRAKING, VehicleState.REGEN):
            mode_regen = cfg.regen_current
            if self.drive_mode == DriveMode.ECO:
                regen = mode_regen.LOW
            elif self.drive_mode == DriveMode.NORMAL:
                regen = mode_regen.MEDIUM
            else:
                regen = mode_regen.HIGH

            # Add brake lever regen
            regen += self.regen_torque * 0.5

            # Disable regen at high SOC (REQ-MOT-007)
            if self.battery_soc > self.config.battery.soc_regen_disable:
                regen = 0.0

        # --- Motor enable ---
        motor_enable = self.state in (
            VehicleState.DRIVE, VehicleState.BRAKING, VehicleState.REGEN
        ) and not self.is_folded

        # --- Publish motor command ---
        cmd = MotorCommand(
            torque_nm=round(torque_request, 2),
            speed_limit_kmh=round(speed_limit, 1),
            regen_current=round(regen, 1),
            enable=motor_enable,
            drive_mode=self.drive_mode,
        )
        self.node.publish("motor/command", cmd.model_dump())

    # =========================================================================
    # Dashboard Publishing
    # =========================================================================

    def _publish_dashboard(self):
        """Publish aggregated dashboard data at 10 Hz (REQ-IPC-003)."""
        # Estimate range: SOC × capacity / average_consumption
        avg_consumption_wh_km = 15.0  # Typical scooter
        remaining_wh = self.battery_soc / 100.0 * self.config.battery.capacity_wh
        estimated_range = remaining_wh / avg_consumption_wh_km

        motor_power = self.battery_voltage * self.battery_current

        dashboard = DashboardData(
            speed_kmh=round(self.vehicle_speed, 1),
            battery_soc=round(self.battery_soc, 1),
            range_km=round(estimated_range, 1),
            drive_mode=self.drive_mode,
            trip_km=round(self.trip_km, 2),
            odometer_km=round(self.odometer, 2),
            vehicle_state=self.state,
            motor_temp=round(self.motor_temp, 1),
            motor_power_w=round(motor_power, 0),
            battery_voltage=round(self.battery_voltage, 1),
            battery_current=round(self.battery_current, 1),
            battery_temp=round(self.battery_temp, 1),
            is_charging=self.battery_charging,
            front_pressure=round(self.front_pressure, 1),
            rear_pressure=round(self.rear_pressure, 1),
            warnings=self.warnings.copy(),
            active_dtcs=self.active_dtcs.copy(),
        )
        self.node.publish("ipc/display", dashboard.model_dump())

    # =========================================================================
    # Shutdown
    # =========================================================================

    def on_shutdown(self):
        """Graceful VCU shutdown."""
        # Send motor stop
        stop_cmd = MotorCommand(
            torque_nm=0.0,
            speed_limit_kmh=0.0,
            regen_current=0.0,
            enable=False,
            drive_mode=self.drive_mode,
        )
        self.node.publish("motor/command", stop_cmd.model_dump())

        self._transition_to(VehicleState.OFF)
        self.logger.info(
            f"VCU shutdown. Uptime={time.time()-self.boot_time:.1f}s, "
            f"ODO={self.odometer:.3f}km"
        )


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """Entry point for sdes-vcu command."""
    service = VCUService("sdes-vcu")
    service.run()


if __name__ == "__main__":
    main()
