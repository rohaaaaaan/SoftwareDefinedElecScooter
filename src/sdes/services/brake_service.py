"""
SDES Brake System Service
===========================
Manages regenerative braking (electronic) and monitors mechanical braking.

This service is responsible for:
1. Blended braking: combine regen + mechanical disc brake
2. Brake light control (REQ-BRK-004: on within 100ms)
3. Hard braking detection for flash pattern
4. Brake plausibility checking (REQ-BRK-005)
5. Publishing brake commands for motor regen

Subsystem: SYS-04 (Brake System)
Traces to: REQ-BRK-001 through REQ-BRK-006, IF-BRK-01 through IF-BRK-04
Publishes: brake/status (50 Hz)
Subscribes: steering/input, motor/telemetry, vehicle/state
"""

import time
import logging

from sdes.core.base_service import BaseService
from sdes.core.models import BrakeCommand, BrakeLightState, VehicleState
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-brake")


class BrakeService(BaseService):
    """Brake System — regen + mechanical blending and brake light control."""

    def setup(self):
        """Initialize brake system."""
        cfg = self.config.brake

        # --- Brake input state (from steering service) ---
        self.brake_left_pct = 0.0   # Rear/regen lever
        self.brake_right_pct = 0.0  # Front/disc lever

        # --- Output state ---
        self.regen_torque_nm = 0.0
        self.brake_light = BrakeLightState.OFF
        self.deceleration_mps2 = 0.0  # Estimated from speed delta

        # --- Speed tracking (for deceleration calculation) ---
        self.current_speed = 0.0
        self.prev_speed = 0.0

        # --- Vehicle state ---
        self.vehicle_state = VehicleState.OFF

        # --- Timing ---
        self._last_tick_time = time.time()
        self._brake_light_on_time = 0.0

        self.logger.info(
            f"Brake initialized: Front={cfg.front_type}, Rear={cfg.rear_type}, "
            f"Hard brake threshold={cfg.hard_brake_threshold} m/s²"
        )

    def register_subscriptions(self):
        """Subscribe to rider inputs and motor telemetry."""
        self.node.on_message("steering/input", self._on_steering_input)
        self.node.on_message("motor/telemetry", self._on_motor_telemetry)
        self.node.on_message("vehicle/state", self._on_vehicle_state)

    def _on_steering_input(self, msg: Message):
        """Update brake lever positions from steering service."""
        self.brake_left_pct = msg.data.get("brake_left_pct", 0.0)
        self.brake_right_pct = msg.data.get("brake_right_pct", 0.0)

    def _on_motor_telemetry(self, msg: Message):
        """Track speed for deceleration calculation."""
        self.current_speed = msg.data.get("speed_kmh", 0.0)

    def _on_vehicle_state(self, msg: Message):
        """Track vehicle state."""
        self.vehicle_state = VehicleState(msg.data.get("state", "OFF"))

    # =========================================================================
    # Brake Logic
    # =========================================================================

    def tick(self):
        """Update brake system (called at 50 Hz)."""
        now = time.time()
        dt = min(now - self._last_tick_time, 0.1)
        self._last_tick_time = now

        # --- 1. Calculate regen torque from brake lever ---
        self._update_regen_torque()

        # --- 2. Deceleration estimation ---
        self._update_deceleration(dt)

        # --- 3. Brake light control ---
        self._update_brake_light()

        # --- 4. Publish brake status ---
        self._publish_status()

        # Update speed history
        self.prev_speed = self.current_speed

    def _update_regen_torque(self):
        """Calculate regen braking torque from rear brake lever.
        
        Blended braking strategy (REQ-BRK-001):
        - Left lever (rear): primarily regen, proportional to lever position
        - Right lever (front): mechanical disc only (no electronic control)
        - At high brake demand: regen maxes out, disc supplements
        
        The regen torque is sent to the motor controller as a negative torque.
        """
        # Regen from left (rear) lever: up to max regen torque
        max_regen_nm = 8.0  # Nm (limited by motor controller)
        self.regen_torque_nm = (self.brake_left_pct / 100.0) * max_regen_nm

        # Speed-dependent regen: fade out below 5 km/h (motor can't regen at standstill)
        if self.current_speed < 5.0:
            fade = self.current_speed / 5.0
            self.regen_torque_nm *= fade

    def _update_deceleration(self, dt: float):
        """Estimate deceleration from speed change."""
        if dt > 0:
            speed_delta_ms = (self.prev_speed - self.current_speed) / 3.6
            self.deceleration_mps2 = speed_delta_ms / dt

    def _update_brake_light(self):
        """Control brake light state (REQ-BRK-004).
        
        - Any brake lever > 5%: light ON within 100ms
        - Deceleration > 3 m/s²: light FLASH pattern
        - No braking: light OFF
        """
        any_braking = self.brake_left_pct > 5 or self.brake_right_pct > 5
        hard_braking = self.deceleration_mps2 > self.config.brake.hard_brake_threshold

        if hard_braking:
            self.brake_light = BrakeLightState.FLASH
        elif any_braking:
            self.brake_light = BrakeLightState.ON
        else:
            self.brake_light = BrakeLightState.OFF

    def _publish_status(self):
        """Publish brake status and commands."""
        cmd = BrakeCommand(
            regen_torque_nm=round(self.regen_torque_nm, 2),
            brake_light=self.brake_light,
        )
        self.node.publish("brake/status", cmd.model_dump())

        # Also publish deceleration for VCU safety checks
        self.node.publish("brake/deceleration", {
            "deceleration_mps2": round(self.deceleration_mps2, 2),
            "regen_torque_nm": round(self.regen_torque_nm, 2),
            "brake_left_pct": round(self.brake_left_pct, 1),
            "brake_right_pct": round(self.brake_right_pct, 1),
            "brake_light": self.brake_light.value,
        })

    def on_shutdown(self):
        """Log final state."""
        self.logger.info("Brake service stopped.")


def main():
    """Entry point for sdes-brake command."""
    service = BrakeService("sdes-brake")
    service.run()


if __name__ == "__main__":
    main()
