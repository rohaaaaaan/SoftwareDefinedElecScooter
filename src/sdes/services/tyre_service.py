"""
SDES Tyre/Wheel Monitoring Service
=====================================
Monitors wheel speed, tyre pressure, and detects wheel slip.

This service is responsible for:
1. Wheel speed sensing (front + rear) from motor RPM
2. Vehicle speed calculation (average of front/rear)
3. Tyre pressure monitoring via TPMS simulation
4. Odometer and trip distance tracking
5. Wheel slip detection (REQ-TYR-002: slip ratio > 15%)
6. Low pressure warnings (REQ-TYR-003)

Physics:
    Speed = RPM × circumference / 60
    Slip ratio = (wheel_speed - vehicle_speed) / max(wheel_speed, vehicle_speed)
    Pressure decay: slow leak simulation + temperature-based inflation

Subsystem: SYS-05 (Tyre/Wheel System)
Traces to: REQ-TYR-001 through REQ-TYR-004, IF-TYR-01 through IF-TYR-03
Publishes: tyre/status (50 Hz for speed, 0.2 Hz for pressure)
Subscribes: motor/telemetry, vehicle/state
"""

import time
import random
import logging

from sdes.core.base_service import BaseService
from sdes.core.models import TyreStatus, VehicleState
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-tyre")


class TyreService(BaseService):
    """Tyre/Wheel Monitoring — speed, pressure, slip detection."""

    def setup(self):
        """Initialize tyre simulation."""
        cfg = self.config.tyre

        # --- Speed state ---
        self.motor_rpm = 0
        self.rear_speed_kmh = 0.0    # Driven wheel (hub motor)
        self.front_speed_kmh = 0.0   # Free-rolling wheel
        self.vehicle_speed_kmh = 0.0

        # --- Pressure state (simulate TPMS) ---
        self.front_pressure = cfg.front_nominal_psi + random.uniform(-1, 1)
        self.rear_pressure = cfg.rear_nominal_psi + random.uniform(-1, 1)
        self.low_pressure_front = False
        self.low_pressure_rear = False

        # --- Distance tracking ---
        self.odometer_km = 0.0
        self.trip_km = 0.0

        # --- Slip detection ---
        self.slip_ratio = 0.0
        self.wheel_slip_detected = False

        # --- Vehicle state ---
        self.vehicle_state = VehicleState.OFF

        # --- Timing ---
        self._last_tick_time = time.time()
        self._last_pressure_check = time.time()

        self.logger.info(
            f"Tyre initialized: {cfg.size}, Circ={cfg.circumference_m}m, "
            f"Front={self.front_pressure:.0f}PSI, Rear={self.rear_pressure:.0f}PSI"
        )

    def register_subscriptions(self):
        """Subscribe to motor telemetry for speed."""
        self.node.on_message("motor/telemetry", self._on_motor_telemetry)
        self.node.on_message("vehicle/state", self._on_vehicle_state)

    def _on_motor_telemetry(self, msg: Message):
        """Get motor RPM for wheel speed calculation."""
        self.motor_rpm = msg.data.get("rpm", 0)

    def _on_vehicle_state(self, msg: Message):
        """Track vehicle state."""
        self.vehicle_state = VehicleState(msg.data.get("state", "OFF"))

    # =========================================================================
    # Simulation
    # =========================================================================

    def tick(self):
        """Update tyre/wheel simulation."""
        now = time.time()
        dt = min(now - self._last_tick_time, 0.1)
        self._last_tick_time = now

        # --- 1. Wheel speed from motor RPM ---
        self._update_speed(dt)

        # --- 2. Distance tracking ---
        self._update_distance(dt)

        # --- 3. Tyre pressure (every 5 seconds) ---
        if now - self._last_pressure_check >= 5.0:
            self._update_pressure()
            self._last_pressure_check = now

        # --- 4. Slip detection ---
        self._detect_slip()

        # --- 5. Publish ---
        self._publish_status()

    def _update_speed(self, dt: float):
        """Calculate wheel speeds from motor RPM.
        
        Rear wheel (driven): directly from motor RPM × circumference
        Front wheel (free): tracks rear with slight noise (sensor resolution)
        """
        cfg = self.config.tyre

        # Rear wheel speed (driven by hub motor)
        # Speed = RPM × circumference / 60 (convert to m/s → km/h)
        self.rear_speed_kmh = (self.motor_rpm * cfg.circumference_m / 60) * 3.6

        # Front wheel (free-rolling): tracks rear with sensor noise
        if self.rear_speed_kmh > 0.5:
            self.front_speed_kmh = self.rear_speed_kmh + random.gauss(0, 0.1)
            self.front_speed_kmh = max(0, self.front_speed_kmh)
        else:
            self.front_speed_kmh = 0.0

        # Vehicle speed = average of front and rear
        if self.rear_speed_kmh > 0.5:
            self.vehicle_speed_kmh = (self.front_speed_kmh + self.rear_speed_kmh) / 2.0
        else:
            self.vehicle_speed_kmh = 0.0

    def _update_distance(self, dt: float):
        """Integrate speed over time for odometer."""
        distance_km = (self.vehicle_speed_kmh / 3600) * dt
        self.odometer_km += distance_km
        self.trip_km += distance_km

    def _update_pressure(self):
        """Simulate tyre pressure changes.
        
        Pressure varies with temperature and has a slow natural leak.
        """
        cfg = self.config.tyre

        # Slow natural leak: ~0.1 PSI per hour (realistic)
        leak_rate = 0.1 / 3600 * 5  # Per 5-second check
        self.front_pressure -= leak_rate + random.gauss(0, 0.01)
        self.rear_pressure -= leak_rate + random.gauss(0, 0.01)

        # Temperature effect: +1 PSI per 5°C above ambient
        # Simplified: higher speed → warmer tyres → higher pressure
        if self.vehicle_speed_kmh > 15:
            self.front_pressure += 0.002
            self.rear_pressure += 0.002

        # Check low pressure thresholds (REQ-TYR-003)
        prev_lpf = self.low_pressure_front
        self.low_pressure_front = self.front_pressure < cfg.low_pressure_psi
        if self.low_pressure_front and not prev_lpf:
            self.logger.warning(
                f"⚠️  Low front tyre pressure: {self.front_pressure:.1f} PSI < {cfg.low_pressure_psi}"
            )
            self.node.publish("safety/alert", {
                "dtc_code": "DTC-TYR-001",
                "subsystem": "Tyre",
                "severity": "WARNING",
                "description": f"Low front tyre pressure: {self.front_pressure:.1f} PSI",
                "action": "SPEED_LIMIT",
                "active": True,
            })

        prev_lpr = self.low_pressure_rear
        self.low_pressure_rear = self.rear_pressure < cfg.low_pressure_psi
        if self.low_pressure_rear and not prev_lpr:
            self.logger.warning(
                f"⚠️  Low rear tyre pressure: {self.rear_pressure:.1f} PSI < {cfg.low_pressure_psi}"
            )
            self.node.publish("safety/alert", {
                "dtc_code": "DTC-TYR-002",
                "subsystem": "Tyre",
                "severity": "WARNING",
                "description": f"Low rear tyre pressure: {self.rear_pressure:.1f} PSI",
                "action": "SPEED_LIMIT",
                "active": True,
            })

    def _detect_slip(self):
        """Wheel slip detection (REQ-TYR-002).
        
        Slip ratio = (rear_speed - front_speed) / max(rear_speed, front_speed)
        > 0.15 (15%) = wheel slip → traction control intervention
        """
        cfg = self.config.tyre
        max_speed = max(self.front_speed_kmh, self.rear_speed_kmh)

        if max_speed > 2.0:
            self.slip_ratio = (self.rear_speed_kmh - self.front_speed_kmh) / max_speed
        else:
            self.slip_ratio = 0.0

        prev_slip = self.wheel_slip_detected
        self.wheel_slip_detected = abs(self.slip_ratio) > cfg.slip_ratio_threshold
        if self.wheel_slip_detected and not prev_slip:
            self.logger.warning(f"⚠️  Wheel slip detected: ratio={self.slip_ratio:.2f}")

    def _publish_status(self):
        """Publish tyre status."""
        status = TyreStatus(
            front_speed_kmh=round(self.front_speed_kmh, 1),
            rear_speed_kmh=round(self.rear_speed_kmh, 1),
            vehicle_speed_kmh=round(self.vehicle_speed_kmh, 1),
            front_pressure_psi=round(self.front_pressure, 1),
            rear_pressure_psi=round(self.rear_pressure, 1),
            odometer_km=round(self.odometer_km, 3),
            trip_km=round(self.trip_km, 3),
            slip_ratio=round(self.slip_ratio, 3),
            low_pressure_front=self.low_pressure_front,
            low_pressure_rear=self.low_pressure_rear,
            wheel_slip_detected=self.wheel_slip_detected,
        )
        self.node.publish("tyre/status", status.model_dump())

    def on_shutdown(self):
        """Log final state."""
        self.logger.info(
            f"Tyre shutdown. Odometer={self.odometer_km:.3f}km, "
            f"Trip={self.trip_km:.3f}km"
        )


def main():
    """Entry point for sdes-tyre command."""
    service = TyreService("sdes-tyre")
    service.run()


if __name__ == "__main__":
    main()
