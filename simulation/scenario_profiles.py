"""
SDES Scenario Profile Library
================================
Pre-built simulation input profiles that generate throttle/brake/steering
values over time. Used by the Scenario Builder to compose test runs.

Each profile block has:
  - type:       string identifier
  - duration_s: how long the block runs
  - evaluate(t, feedback): returns {throttle, brake_left, brake_right, steer_angle}
    where t is elapsed time within this block and feedback is live telemetry.
"""

import math
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("sdes.scenario")


# =============================================================================
# Base Profile Block
# =============================================================================

@dataclass
class ProfileBlock:
    """Base class for all scenario profile blocks."""
    type: str = "base"
    duration_s: float = 5.0
    label: str = ""
    params: dict = field(default_factory=dict)

    def evaluate(self, t: float, feedback: Optional[dict] = None) -> dict:
        """
        Evaluate the profile at time t (seconds into this block).

        Args:
            t: elapsed time within this block (0 to duration_s)
            feedback: optional live telemetry data (speed, soc, etc.)

        Returns:
            dict with keys: throttle (0-100), brake_left (0-100),
                           brake_right (0-100), steer_angle (-45 to 45)
        """
        return {
            "throttle": 0.0,
            "brake_left": 0.0,
            "brake_right": 0.0,
            "steer_angle": 0.0,
        }

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "duration_s": self.duration_s,
            "label": self.label,
            "params": self.params,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ProfileBlock":
        """Factory: create the right subclass from a dict."""
        block_type = data.get("type", "base")
        factory = PROFILE_REGISTRY.get(block_type, ProfileBlock)
        return factory(
            duration_s=data.get("duration_s", 5.0),
            label=data.get("label", ""),
            params=data.get("params", {}),
        )


# =============================================================================
# Throttle Ramp — Linear ramp from 0 to target%
# =============================================================================

@dataclass
class ThrottleRamp(ProfileBlock):
    """Ramps throttle linearly from 0 to target_pct over the full duration."""
    type: str = "throttle_ramp"
    label: str = "Throttle Ramp"

    def evaluate(self, t: float, feedback: Optional[dict] = None) -> dict:
        target = self.params.get("target_pct", 80.0)
        ramp_time = self.params.get("ramp_time_s", self.duration_s)

        if ramp_time <= 0:
            throttle = target
        elif t < ramp_time:
            throttle = (t / ramp_time) * target
        else:
            throttle = target

        return {
            "throttle": max(0, min(100, throttle)),
            "brake_left": 0.0,
            "brake_right": 0.0,
            "steer_angle": 0.0,
        }


# =============================================================================
# Constant Speed — PID-style throttle hold at target speed
# =============================================================================

@dataclass
class ConstantSpeed(ProfileBlock):
    """Holds throttle to maintain a target speed using simple P-control."""
    type: str = "constant_speed"
    label: str = "Constant Speed"

    def __post_init__(self):
        self._integral = 0.0
        self._last_error = 0.0
        self._last_throttle = 50.0  # Start at reasonable throttle

    def evaluate(self, t: float, feedback: Optional[dict] = None) -> dict:
        target_kmh = self.params.get("target_kmh", 25.0)

        if feedback is None:
            # No feedback available — use open-loop estimate
            # Assume ~40% throttle ≈ 25 km/h for the scooter
            throttle = (target_kmh / 35.0) * 100.0
        else:
            current_speed = feedback.get("speed_kmh", 0.0)
            error = target_kmh - current_speed

            # PID gains (tuned for scooter response)
            kp = 3.0
            ki = 0.5
            kd = 0.8

            self._integral += error * 0.02  # ~ 50 Hz tick
            self._integral = max(-50, min(50, self._integral))  # Anti-windup

            derivative = (error - self._last_error) / 0.02
            self._last_error = error

            throttle = self._last_throttle + kp * error + ki * self._integral + kd * derivative
            throttle = max(0, min(100, throttle))
            self._last_throttle = throttle

        return {
            "throttle": max(0, min(100, throttle)),
            "brake_left": 0.0,
            "brake_right": 0.0,
            "steer_angle": 0.0,
        }


# =============================================================================
# Coast — Release throttle, no brakes
# =============================================================================

@dataclass
class Coast(ProfileBlock):
    """Releases throttle and lets the vehicle coast naturally."""
    type: str = "coast"
    label: str = "Coast"

    def evaluate(self, t: float, feedback: Optional[dict] = None) -> dict:
        return {
            "throttle": 0.0,
            "brake_left": 0.0,
            "brake_right": 0.0,
            "steer_angle": 0.0,
        }


# =============================================================================
# Brake — Apply brakes with configurable intensity
# =============================================================================

@dataclass
class BrakeBlock(ProfileBlock):
    """Applies braking with a ramp-up to target intensity."""
    type: str = "brake"
    label: str = "Brake"

    def evaluate(self, t: float, feedback: Optional[dict] = None) -> dict:
        intensity = self.params.get("intensity_pct", 50.0)
        ramp_s = self.params.get("ramp_s", 1.0)
        # Split: rear (regen) = 60%, front (disc) = 40%
        split_rear = self.params.get("split_rear", 0.6)

        if ramp_s <= 0:
            factor = 1.0
        elif t < ramp_s:
            factor = t / ramp_s
        else:
            factor = 1.0

        brake_total = intensity * factor
        return {
            "throttle": 0.0,
            "brake_left": max(0, min(100, brake_total * split_rear)),
            "brake_right": max(0, min(100, brake_total * (1 - split_rear))),
            "steer_angle": 0.0,
        }


# =============================================================================
# Drive Cycle — Pre-defined speed/throttle profiles
# =============================================================================

# Simplified drive cycle lookup tables
# Format: list of (time_s, throttle_pct, brake_pct)
# These are simplified synthetic representations

DRIVE_CYCLES = {
    "urban": {
        "label": "Urban Commute",
        "duration_s": 60.0,
        "points": [
            # (time_s, throttle%, brake%)
            (0, 0, 0),        # Start
            (3, 40, 0),       # Gentle start
            (6, 60, 0),       # Accelerate
            (10, 60, 0),      # Cruise 30 km/h zone
            (15, 0, 0),       # Coast approaching signal
            (18, 0, 40),      # Brake for red light
            (20, 0, 0),       # Stop
            (25, 0, 0),       # Wait at light
            (28, 50, 0),      # Green light, accelerate
            (32, 70, 0),      # Faster road
            (38, 70, 0),      # Cruise
            (42, 0, 0),       # Coast
            (44, 0, 30),      # Brake for traffic
            (46, 0, 0),       # Slow
            (48, 40, 0),      # Re-accelerate
            (52, 50, 0),      # Moderate cruise
            (56, 0, 0),       # Coast
            (58, 0, 50),      # Final brake
            (60, 0, 0),       # Stop
        ],
    },

    "highway": {
        "label": "Highway Run",
        "duration_s": 60.0,
        "points": [
            (0, 0, 0),
            (5, 60, 0),       # Accelerate onto highway
            (10, 80, 0),      # Merge speed
            (15, 90, 0),      # Cruising speed
            (40, 90, 0),      # Long cruise
            (42, 0, 0),       # Coast
            (45, 0, 30),      # Light braking
            (48, 70, 0),      # Re-accelerate
            (55, 70, 0),      # Cruise
            (57, 0, 0),       # Coast
            (59, 0, 40),      # Exit ramp brake
            (60, 0, 0),       # Stop
        ],
    },

    "mixed": {
        "label": "Mixed Driving",
        "duration_s": 60.0,
        "points": [
            (0, 0, 0),
            (2, 30, 0),       # Residential start
            (5, 50, 0),       # Main road
            (8, 0, 0),        # Coast for speed bump
            (10, 0, 20),      # Slow for speed bump
            (12, 60, 0),      # Accelerate
            (18, 80, 0),      # Open road cruise
            (25, 80, 0),      # Sustained cruise
            (28, 0, 0),       # Coast
            (30, 0, 60),      # Hard brake (pedestrian)
            (32, 0, 0),       # Stop
            (35, 40, 0),      # Resume
            (38, 50, 0),      # Moderate speed
            (42, 0, 0),       # Coast approaching roundabout
            (44, 0, 30),      # Brake for roundabout
            (46, 30, 0),      # Through roundabout
            (48, 60, 0),      # Exit and accelerate
            (52, 70, 0),      # Cruise
            (56, 0, 0),       # Coast
            (58, 0, 45),      # Final brake
            (60, 0, 0),       # Arrive
        ],
    },
}


@dataclass
class DriveCycleBlock(ProfileBlock):
    """Follows a pre-defined drive cycle with interpolated throttle/brake."""
    type: str = "drive_cycle"
    label: str = "Drive Cycle"

    def evaluate(self, t: float, feedback: Optional[dict] = None) -> dict:
        cycle_name = self.params.get("cycle_name", "urban")
        cycle = DRIVE_CYCLES.get(cycle_name, DRIVE_CYCLES["urban"])
        points = cycle["points"]

        # Override duration from cycle
        self.duration_s = cycle["duration_s"]

        # Interpolate between points
        throttle = 0.0
        brake = 0.0

        for i in range(len(points) - 1):
            t0, thr0, brk0 = points[i]
            t1, thr1, brk1 = points[i + 1]

            if t0 <= t < t1:
                frac = (t - t0) / (t1 - t0)
                throttle = thr0 + frac * (thr1 - thr0)
                brake = brk0 + frac * (brk1 - brk0)
                break
        else:
            # Past the last point
            _, throttle, brake = points[-1]

        # Split brake: rear 60%, front 40%
        return {
            "throttle": max(0, min(100, throttle)),
            "brake_left": max(0, min(100, brake * 0.6)),
            "brake_right": max(0, min(100, brake * 0.4)),
            "steer_angle": 0.0,
        }


# =============================================================================
# Scenario Manager — Sequences profile blocks
# =============================================================================

class ScenarioManager:
    """
    Manages a sequence of profile blocks and evaluates the composite
    throttle/brake/steer signals at any given simulation time.
    """

    def __init__(self):
        self.blocks: list[ProfileBlock] = []
        self.active = False
        self.start_time: float = 0.0
        self._current_block_idx: int = 0
        self._block_start_time: float = 0.0

    @property
    def total_duration(self) -> float:
        return sum(b.duration_s for b in self.blocks)

    @property
    def current_block(self) -> Optional[ProfileBlock]:
        if 0 <= self._current_block_idx < len(self.blocks):
            return self.blocks[self._current_block_idx]
        return None

    def load(self, block_dicts: list[dict]):
        """Load a scenario from a list of block dictionaries."""
        self.blocks = [ProfileBlock.from_dict(d) for d in block_dicts]
        self._current_block_idx = 0
        self._block_start_time = 0.0
        self.active = False
        logger.info(
            f"Scenario loaded: {len(self.blocks)} blocks, "
            f"total {self.total_duration:.1f}s"
        )

    def start(self, sim_time: float):
        """Start executing the scenario at the given simulation time."""
        if not self.blocks:
            logger.warning("Cannot start empty scenario")
            return
        self.active = True
        self.start_time = sim_time
        self._current_block_idx = 0
        self._block_start_time = sim_time
        logger.info("Scenario started")

    def clear(self):
        """Clear the scenario and revert to default behavior."""
        self.blocks.clear()
        self.active = False
        self._current_block_idx = 0
        logger.info("Scenario cleared")

    def evaluate(self, sim_time: float, feedback: Optional[dict] = None) -> Optional[dict]:
        """
        Evaluate the scenario at the given simulation time.

        Returns None if the scenario is not active or has completed.
        Returns the throttle/brake/steer override dict otherwise.
        """
        if not self.active or not self.blocks:
            return None

        elapsed = sim_time - self.start_time
        if elapsed < 0:
            return None

        # Walk through blocks to find current one
        cumulative = 0.0
        for i, block in enumerate(self.blocks):
            if cumulative + block.duration_s > elapsed:
                # This is the active block
                if i != self._current_block_idx:
                    self._current_block_idx = i
                    self._block_start_time = self.start_time + cumulative
                    logger.info(
                        f"Scenario block {i+1}/{len(self.blocks)}: "
                        f"{block.label} ({block.type})"
                    )

                block_elapsed = elapsed - cumulative
                return block.evaluate(block_elapsed, feedback)

            cumulative += block.duration_s

        # Scenario complete
        logger.info("Scenario completed")
        self.active = False
        return None

    def get_status(self) -> dict:
        """Get current scenario status for the frontend."""
        if not self.blocks:
            return {"loaded": False}

        return {
            "loaded": True,
            "active": self.active,
            "total_blocks": len(self.blocks),
            "current_block_idx": self._current_block_idx if self.active else -1,
            "current_block_type": (
                self.blocks[self._current_block_idx].type
                if self.active and 0 <= self._current_block_idx < len(self.blocks)
                else None
            ),
            "total_duration_s": self.total_duration,
            "blocks": [b.to_dict() for b in self.blocks],
        }


# =============================================================================
# Profile Registry — Maps type strings to classes
# =============================================================================

PROFILE_REGISTRY: dict[str, type] = {
    "throttle_ramp": ThrottleRamp,
    "constant_speed": ConstantSpeed,
    "coast": Coast,
    "brake": BrakeBlock,
    "drive_cycle": DriveCycleBlock,
}


# Available profiles for the frontend palette
PROFILE_CATALOG = [
    {
        "type": "throttle_ramp",
        "label": "Throttle Ramp",
        "icon": "↗️",
        "description": "Linear throttle increase to target %",
        "default_duration_s": 5.0,
        "default_params": {"target_pct": 80, "ramp_time_s": 5},
        "param_schema": [
            {"key": "target_pct", "label": "Target %", "min": 0, "max": 100, "step": 5, "default": 80},
            {"key": "ramp_time_s", "label": "Ramp Time (s)", "min": 0.5, "max": 30, "step": 0.5, "default": 5},
        ],
    },
    {
        "type": "constant_speed",
        "label": "Constant Speed",
        "icon": "→",
        "description": "Hold target speed via PID control",
        "default_duration_s": 15.0,
        "default_params": {"target_kmh": 25},
        "param_schema": [
            {"key": "target_kmh", "label": "Target km/h", "min": 5, "max": 45, "step": 1, "default": 25},
        ],
    },
    {
        "type": "coast",
        "label": "Coast",
        "icon": "↘️",
        "description": "Release throttle, no brakes — vehicle decelerates naturally",
        "default_duration_s": 5.0,
        "default_params": {},
        "param_schema": [],
    },
    {
        "type": "brake",
        "label": "Brake",
        "icon": "⏹",
        "description": "Apply brakes with configurable intensity and ramp",
        "default_duration_s": 3.0,
        "default_params": {"intensity_pct": 50, "ramp_s": 1.0, "split_rear": 0.6},
        "param_schema": [
            {"key": "intensity_pct", "label": "Intensity %", "min": 10, "max": 100, "step": 5, "default": 50},
            {"key": "ramp_s", "label": "Ramp (s)", "min": 0.1, "max": 5, "step": 0.1, "default": 1.0},
            {"key": "split_rear", "label": "Rear Split", "min": 0, "max": 1, "step": 0.1, "default": 0.6},
        ],
    },
    {
        "type": "drive_cycle",
        "label": "Drive Cycle",
        "icon": "🔄",
        "description": "Pre-defined urban/highway/mixed driving pattern",
        "default_duration_s": 60.0,
        "default_params": {"cycle_name": "urban"},
        "param_schema": [
            {"key": "cycle_name", "label": "Cycle", "options": ["urban", "highway", "mixed"], "default": "urban"},
        ],
    },
]
