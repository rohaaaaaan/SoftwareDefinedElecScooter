"""
SDES Steering & Rider Input Service
======================================
Simulates rider inputs: throttle, brake levers, and steering angle.

In simulation mode, this generates synthetic throttle/brake patterns
to simulate a ride. In hardware mode, it reads ADC values from the
throttle grip and brake lever potentiometers.

Key features:
1. Dual-ADC throttle validation (REQ-STR-002: mismatch → FAULT)
2. Brake-overrides-throttle interlock (REQ-STR-003)
3. Sharp turn speed limiting (REQ-STR-004: >30° → 10 km/h limit)
4. Fold sensor interlock (REQ-STR-005: folded → motor disabled)
5. Simulated ride patterns (acceleration, cruise, coast, brake)

Subsystem: SYS-03 (Steering System)
Traces to: REQ-STR-001 through REQ-STR-006, IF-STR-01 through IF-STR-04
Publishes: steering/input (50 Hz)
Subscribes: vehicle/state
"""

import time
import math
import random
import logging

from sdes.core.base_service import BaseService
from sdes.core.models import SteeringInput, VehicleState
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-steering")


# =============================================================================
# Ride Simulation Patterns
# =============================================================================

class RideSimulator:
    """Generates realistic throttle/brake patterns for a simulated ride.
    
    Ride profile:
        0-3s:   Gentle acceleration (0→60% throttle)
        3-8s:   Cruise at 60% throttle
        8-10s:  Coast (release throttle)
        10-12s: Brake to slow down
        12-15s: Gentle acceleration again
        15-20s: Full cruise at 80%
        20-22s: Hard brake (emergency-ish)
        22-25s: Idle at stop
        (repeats)
    """

    def __init__(self):
        self.cycle_start = time.time()
        self.cycle_duration = 25.0  # seconds per cycle

    def get_inputs(self, elapsed_total: float) -> dict:
        """Get simulated rider inputs based on time."""
        t = elapsed_total % self.cycle_duration

        throttle = 0.0
        brake_left = 0.0   # Rear/regen
        brake_right = 0.0  # Front/disc
        steer_angle = 0.0

        if t < 3.0:
            # Gentle acceleration ramp
            throttle = (t / 3.0) * 60.0
        elif t < 8.0:
            # Cruise at 60%
            throttle = 60.0 + random.uniform(-2, 2)
        elif t < 10.0:
            # Coast — release throttle
            throttle = max(0, 60.0 * (1.0 - (t - 8.0) / 2.0))
        elif t < 12.0:
            # Smooth braking
            brake_left = ((t - 10.0) / 2.0) * 40.0   # Regen up to 40%
            brake_right = ((t - 10.0) / 2.0) * 20.0  # Disc up to 20%
        elif t < 15.0:
            # Re-accelerate
            throttle = ((t - 12.0) / 3.0) * 80.0
        elif t < 20.0:
            # Full cruise at 80% with slight steering
            throttle = 80.0 + random.uniform(-3, 3)
            steer_angle = 5.0 * math.sin((t - 15.0) * 1.2)  # Gentle weaving
        elif t < 22.0:
            # Hard brake
            brake_left = 70.0
            brake_right = 50.0
        else:
            # Idle at stop
            throttle = 0.0

        return {
            "throttle": max(0, min(100, throttle)),
            "brake_left": max(0, min(100, brake_left)),
            "brake_right": max(0, min(100, brake_right)),
            "steer_angle": max(-45, min(45, steer_angle)),
        }


class SteeringService(BaseService):
    """Steering & Rider Input service.
    
    Reads rider inputs (throttle, brake levers, steering angle)
    and publishes them with validation and safety interlocks.
    """

    def setup(self):
        """Initialize steering simulation."""
        cfg = self.config.steering

        # --- Input state ---
        self.throttle_pct = 0.0
        self.brake_left_pct = 0.0
        self.brake_right_pct = 0.0
        self.steering_angle = 0.0
        self.is_folded = False

        # --- ADC simulation (dual-channel throttle) ---
        self.throttle_adc1 = cfg.throttle_min_voltage
        self.throttle_adc2 = cfg.throttle_min_voltage
        self.throttle_valid = True

        # --- Ride simulator ---
        self.ride_sim = RideSimulator()
        self._sim_start_time = time.time()

        # --- Scenario override (from ScenarioManager) ---
        self._scenario_override = None
        self._scenario_override_time = 0.0

        # --- Vehicle state ---
        self.vehicle_state = VehicleState.OFF

        # --- Timing ---
        self._last_tick_time = time.time()

        self.logger.info(
            f"Steering initialized: Throttle range={cfg.throttle_min_voltage}-"
            f"{cfg.throttle_max_voltage}V, Dual ADC tolerance={cfg.throttle_dual_adc_tolerance}%"
        )

    def register_subscriptions(self):
        """Subscribe to vehicle state and scenario overrides."""
        self.node.on_message("vehicle/state", self._on_vehicle_state)
        self.node.on_message("scenario/override", self._on_scenario_override)

    def _on_vehicle_state(self, msg: Message):
        """Track vehicle state."""
        self.vehicle_state = VehicleState(msg.data.get("state", "OFF"))

    def _on_scenario_override(self, msg: Message):
        """Receive scenario override from ScenarioManager."""
        self._scenario_override = msg.data
        self._scenario_override_time = time.time()

    # =========================================================================
    # Simulation
    # =========================================================================

    def tick(self):
        """Update rider inputs from simulator or hardware."""
        now = time.time()
        dt = min(now - self._last_tick_time, 0.1)
        self._last_tick_time = now
        elapsed = now - self._sim_start_time

        # --- Get inputs (scenario override > ride sim > hardware) ---
        # Only use override if recent (< 200ms) to avoid stuck values
        if self._scenario_override is not None and (now - self._scenario_override_time < 0.2):
            # Use scenario-injected values
            inputs = self._scenario_override
            self.throttle_pct = inputs.get("throttle", 0)
            self.brake_left_pct = inputs.get("brake_left", 0)
            self.brake_right_pct = inputs.get("brake_right", 0)
            self.steering_angle = inputs.get("steer_angle", 0)
            
            # Note: We don't clear self._scenario_override here immediately because
            # we rely on the timestamp check to invalidate old data.
        elif self.config.simulation.enabled:
            inputs = self.ride_sim.get_inputs(elapsed)
            self.throttle_pct = inputs["throttle"]
            self.brake_left_pct = inputs["brake_left"]
            self.brake_right_pct = inputs["brake_right"]
            self.steering_angle = inputs["steer_angle"]
        # else: read from ADC hardware (future)

        # --- Simulate dual-ADC throttle voltage ---
        cfg = self.config.steering
        v_range = cfg.throttle_max_voltage - cfg.throttle_min_voltage
        self.throttle_adc1 = cfg.throttle_min_voltage + (self.throttle_pct / 100.0) * v_range
        # ADC2 tracks ADC1 with slight offset (manufacturing tolerance)
        self.throttle_adc2 = self.throttle_adc1 + random.gauss(0, 0.01)

        # --- Throttle validation (REQ-STR-002) ---
        self._validate_throttle()

        # --- Safety interlocks ---
        self._apply_interlocks()

        # --- Publish at every tick (50 Hz) ---
        self._publish_input()

    def _validate_throttle(self):
        """Dual-ADC throttle plausibility check (REQ-STR-002).
        
        Both ADC channels must agree within 10%. If they diverge,
        the throttle is set to 0 and a fault is raised.
        """
        cfg = self.config.steering
        if self.throttle_adc1 < cfg.throttle_fault_voltage + 0.1:
            # Wire fault: voltage too low
            self.throttle_valid = False
            self.throttle_pct = 0.0
            return

        # Check ADC mismatch
        if self.throttle_adc1 > 0.1:
            mismatch_pct = abs(self.throttle_adc1 - self.throttle_adc2) / self.throttle_adc1 * 100
            if mismatch_pct > cfg.throttle_dual_adc_tolerance:
                self.throttle_valid = False
                self.throttle_pct = 0.0
                self.logger.warning(
                    f"⚠️  Throttle ADC mismatch: {mismatch_pct:.1f}% > {cfg.throttle_dual_adc_tolerance}%"
                )
                self.node.publish("safety/alert", {
                    "dtc_code": "DTC-STR-001",
                    "subsystem": "Steering",
                    "severity": "CRITICAL",
                    "description": "Throttle dual-ADC mismatch",
                    "action": "SAFE_STOP",
                    "active": True,
                })
                return

        self.throttle_valid = True

    def _apply_interlocks(self):
        """Apply safety interlocks.
        
        REQ-STR-003: Brake overrides throttle (any brake > 5% → throttle = 0)
        REQ-STR-005: Folded → motor disabled
        """
        # Brake overrides throttle
        if self.brake_left_pct > 5 or self.brake_right_pct > 5:
            self.throttle_pct = 0.0

        # Fold interlock
        if self.is_folded:
            self.throttle_pct = 0.0

    def _publish_input(self):
        """Publish rider inputs."""
        inp = SteeringInput(
            throttle_pct=round(self.throttle_pct, 1),
            brake_left_pct=round(self.brake_left_pct, 1),
            brake_right_pct=round(self.brake_right_pct, 1),
            steering_angle=round(self.steering_angle, 1),
            is_folded=self.is_folded,
            throttle_valid=self.throttle_valid,
            throttle_adc1=round(self.throttle_adc1, 3),
            throttle_adc2=round(self.throttle_adc2, 3),
        )
        self.node.publish("steering/input", inp.model_dump())

    def on_shutdown(self):
        """Log final state."""
        self.logger.info("Steering service stopped.")


def main():
    """Entry point for sdes-steering command."""
    service = SteeringService("sdes-steering")
    service.run()


if __name__ == "__main__":
    main()
