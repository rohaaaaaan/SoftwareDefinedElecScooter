"""
SDES Suspension Monitoring Service
=====================================
Monitors front fork and rear suspension displacement and vibration.

This service is responsible for:
1. Ride height sensing (front + rear displacement)
2. Vibration monitoring (accelerometer simulation)
3. Rough road detection (REQ-SUS-003: vibration > threshold → adapt damping)
4. Bump event logging

Physics:
    Displacement: Spring-mass-damper response to road input
    Vibration: RMS of accelerometer readings over sliding window

Subsystem: SYS-07 (Suspension System)
Traces to: REQ-SUS-001 through REQ-SUS-004, IF-SUS-01, IF-SUS-02
Publishes: suspension/status (10 Hz)
Subscribes: tyre/status, vehicle/state
"""

import time
import math
import random
import logging
from collections import deque

from sdes.core.base_service import BaseService
from sdes.core.models import SuspensionStatus, VehicleState
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-suspension")


class SuspensionService(BaseService):
    """Suspension Monitor — ride height, vibration, rough road detection."""

    def setup(self):
        """Initialize suspension simulation."""
        cfg = self.config.suspension

        # --- Displacement state ---
        self.front_displacement = 0.0   # mm (0 = full extension)
        self.rear_displacement = 0.0    # mm

        # --- Vibration state ---
        self.vibration_g = 0.0
        self._accel_history = deque(maxlen=50)  # Last 50 samples for RMS
        self.rough_road_detected = False

        # --- Vehicle state ---
        self.vehicle_state = VehicleState.OFF
        self.vehicle_speed = 0.0

        # --- Timing ---
        self._last_tick_time = time.time()
        self._last_publish = time.time()
        self._publish_interval = 1.0 / cfg.sensing_rate_hz  # 10 Hz

        # --- Simulation: road profile ---
        self._sim_time = 0.0

        self.logger.info(
            f"Suspension initialized: Front travel={cfg.front_travel_mm}mm, "
            f"Rear travel={cfg.rear_travel_mm}mm, "
            f"Rough road threshold={cfg.rough_road_threshold_g}g"
        )

    def register_subscriptions(self):
        """Subscribe to tyre status (for speed) and vehicle state."""
        self.node.on_message("tyre/status", self._on_tyre_status)
        self.node.on_message("vehicle/state", self._on_vehicle_state)

    def _on_tyre_status(self, msg: Message):
        """Track vehicle speed for suspension response."""
        self.vehicle_speed = msg.data.get("vehicle_speed_kmh", 0.0)

    def _on_vehicle_state(self, msg: Message):
        """Track vehicle state."""
        self.vehicle_state = VehicleState(msg.data.get("state", "OFF"))

    # =========================================================================
    # Simulation
    # =========================================================================

    def tick(self):
        """Update suspension simulation."""
        now = time.time()
        dt = min(now - self._last_tick_time, 0.1)
        self._last_tick_time = now
        self._sim_time += dt

        # --- 1. Simulate road surface input ---
        self._simulate_road_input(dt)

        # --- 2. Calculate vibration RMS ---
        self._update_vibration()

        # --- 3. Rough road detection ---
        self._detect_rough_road()

        # --- 4. Publish at 10 Hz ---
        if now - self._last_publish >= self._publish_interval:
            self._publish_status()
            self._last_publish = now

    def _simulate_road_input(self, dt: float):
        """Simulate road surface → suspension response.
        
        Road model: superposition of periodic bumps and random noise.
        At higher speeds, bumps come faster and have more energy.
        """
        cfg = self.config.suspension
        t = self._sim_time

        # Base road input: periodic small bumps + random
        speed_factor = self.vehicle_speed / 25.0  # Normalize to max speed

        if self.vehicle_speed < 1.0:
            # Stationary: minimal compression from rider weight
            road_front = 3.0  # Static sag
            road_rear = 4.0
        else:
            # Speed-dependent road excitation
            # Small regular bumps (pavement joints every ~3m)
            bump_freq = self.vehicle_speed / 3.6 / 3.0  # Hz based on speed
            periodic = math.sin(2 * math.pi * bump_freq * t) * 2.0

            # Random road roughness (higher at speed)
            noise = random.gauss(0, 1.5 * speed_factor)

            # Occasional bigger bump (pothole simulation)
            big_bump = 0.0
            if random.random() < 0.002 * speed_factor:  # ~0.2% chance per tick
                big_bump = random.uniform(5, 15) * speed_factor

            road_front = 3.0 + periodic + noise + big_bump * 0.8
            road_rear = 4.0 + periodic * 0.9 + noise * 1.1 + big_bump

        # Clamp to travel limits
        self.front_displacement = max(0, min(cfg.front_travel_mm, road_front))
        self.rear_displacement = max(0, min(cfg.rear_travel_mm, road_rear))

        # Vertical acceleration from displacement changes
        accel_g = abs(road_front - 3.0) * 0.15 + random.gauss(0, 0.05)
        self._accel_history.append(accel_g)

    def _update_vibration(self):
        """Calculate vibration as RMS of recent accelerometer readings."""
        if len(self._accel_history) > 0:
            sum_sq = sum(a ** 2 for a in self._accel_history)
            self.vibration_g = (sum_sq / len(self._accel_history)) ** 0.5
        else:
            self.vibration_g = 0.0

    def _detect_rough_road(self):
        """Detect rough road conditions (REQ-SUS-003)."""
        threshold = self.config.suspension.rough_road_threshold_g
        prev = self.rough_road_detected
        self.rough_road_detected = self.vibration_g > threshold

        if self.rough_road_detected and not prev:
            self.logger.info(f"🛣️  Rough road detected: vibration={self.vibration_g:.2f}g")
        elif not self.rough_road_detected and prev:
            self.logger.info(f"🛣️  Smooth road resumed: vibration={self.vibration_g:.2f}g")

    def _publish_status(self):
        """Publish suspension status at 10 Hz."""
        status = SuspensionStatus(
            front_displacement_mm=round(self.front_displacement, 1),
            rear_displacement_mm=round(self.rear_displacement, 1),
            vibration_g=round(self.vibration_g, 2),
            rough_road_detected=self.rough_road_detected,
        )
        self.node.publish("suspension/status", status.model_dump())

    def on_shutdown(self):
        """Log final state."""
        self.logger.info("Suspension service stopped.")


def main():
    """Entry point for sdes-suspension command."""
    service = SuspensionService("sdes-suspension")
    service.run()


if __name__ == "__main__":
    main()
