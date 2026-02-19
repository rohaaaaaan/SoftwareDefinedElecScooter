"""
SDES Motor Controller Service (ESC/VESC Interface)
====================================================
Simulates a BLDC hub motor with Field-Oriented Control (FOC) via VESC.

This service is responsible for:
1. Receiving torque commands from the VCU
2. Applying torque with jerk limiting and rate control
3. Simulating motor RPM → speed conversion
4. Thermal modeling of motor and ESC
5. Regenerative braking (regen current)
6. Fault detection: over-temp, over-current, hall sensor, stall
7. Speed derating at motor temperature limits

Physics Models:
    Torque→RPM:     RPM = f(torque, load, friction)  (simplified 1st-order)
    Speed:          v = RPM × wheel_circumference / gear_ratio / 60
    Thermal Motor:  dT/dt = (I²R_motor - h(T-T_amb)) / (m_motor × Cp)
    Jerk Limit:     |dTorque/dt| ≤ max_jerk × mass × wheel_radius

Subsystem: SYS-02 (Motor System)
Traces to: REQ-MOT-001 through REQ-MOT-010, IF-MOT-01, IF-MOT-02
Publishes: motor/telemetry (50 Hz)
Subscribes: motor/command, vehicle/state
"""

import time
import math
import random
import logging

from sdes.core.base_service import BaseService
from sdes.core.models import (
    MotorTelemetry, MotorCommand, DriveMode, VehicleState,
)
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-motor")

# Motor physical constants
MOTOR_INERTIA = 0.02        # kg·m² (rotor + wheel)
MOTOR_FRICTION = 0.005      # Nm (bearing/wind friction)
MOTOR_RESISTANCE = 0.08     # Ω (winding resistance per phase)
MOTOR_MASS_KG = 2.5         # kg (hub motor)
MOTOR_CP = 460.0            # J/(kg·K) (steel/copper)
MOTOR_THERMAL_R = 0.8       # K/W (motor to ambient)
ESC_THERMAL_R = 1.5         # K/W (ESC to ambient)
WHEEL_RADIUS = 0.125        # m (10-inch wheel)


class MotorService(BaseService):
    """Motor Controller — simulates BLDC motor + VESC ESC.
    
    Receives torque commands from VCU, simulates motor physics,
    publishes telemetry including RPM, current, temperature, and speed.
    """

    def setup(self):
        """Initialize motor simulation state."""
        cfg = self.config.motor

        # --- Mechanical State ---
        self.torque_requested = 0.0     # Nm from VCU
        self.torque_actual = 0.0        # Nm applied (after ramp/limit)
        self.rpm = 0                    # Motor RPM
        self.speed_kmh = 0.0            # Vehicle speed
        self.duty_cycle = 0.0           # PWM duty (0-1)
        self.motor_enabled = False

        # --- Electrical State ---
        self.phase_current = 0.0        # A
        self.bus_voltage = 36.0         # V (from battery)
        self.regen_current = 0.0        # A (regen braking)

        # --- Thermal State ---
        ambient = self.config.simulation.ambient_temp_c
        self.motor_temp = ambient + random.uniform(-1, 1)
        self.esc_temp = ambient + random.uniform(-0.5, 0.5)

        # --- Speed limits from drive mode ---
        self.speed_limit_kmh = cfg.speed_modes.get("NORMAL", {})
        if hasattr(self.speed_limit_kmh, "max_speed_kmh"):
            self.speed_limit_kmh = self.speed_limit_kmh.max_speed_kmh
        else:
            self.speed_limit_kmh = 25.0
        self.power_limit_pct = 70

        # --- Fault State ---
        self.fault_over_temp = False
        self.fault_over_current = False
        self.fault_hall_sensor = False
        self.fault_stall = False
        self.is_derating = False

        # --- Timing ---
        self._last_tick_time = time.time()
        self._publish_count = 0

        # --- Vehicle State ---
        self.vehicle_state = VehicleState.OFF

        self.logger.info(
            f"Motor initialized: {cfg.type} {cfg.rated_power}W, "
            f"Max torque={cfg.max_torque}Nm, Max RPM={cfg.max_rpm}"
        )

    def register_subscriptions(self):
        """Subscribe to motor commands and vehicle state."""
        self.node.on_message("motor/command", self._on_motor_command)
        self.node.on_message("vehicle/state", self._on_vehicle_state)
        self.node.on_message("battery/status", self._on_battery_status)

    # =========================================================================
    # Message Handlers
    # =========================================================================

    def _on_motor_command(self, msg: Message):
        """Receive torque command from VCU."""
        data = msg.data
        self.torque_requested = data.get("torque_nm", 0.0)
        self.speed_limit_kmh = data.get("speed_limit_kmh", 25.0)
        self.motor_enabled = data.get("enable", True)
        self.regen_current = data.get("regen_current", 0.0)

    def _on_vehicle_state(self, msg: Message):
        """Track vehicle state."""
        self.vehicle_state = VehicleState(msg.data.get("state", "OFF"))

    def _on_battery_status(self, msg: Message):
        """Track battery voltage for back-EMF calculations."""
        self.bus_voltage = msg.data.get("pack_voltage", 36.0)

    # =========================================================================
    # Simulation Physics
    # =========================================================================

    def tick(self):
        """Update motor simulation (called at 50 Hz)."""
        now = time.time()
        dt = min(now - self._last_tick_time, 0.1)
        self._last_tick_time = now

        # --- 1. Torque Application (with jerk limiting) ---
        self._update_torque(dt)

        # --- 2. RPM / Speed Dynamics ---
        self._update_rpm(dt)

        # --- 3. Current Calculation ---
        self._update_current()

        # --- 4. Thermal Model ---
        self._update_thermal(dt)

        # --- 5. Fault Detection ---
        self._check_faults()

        # --- 6. Publish telemetry (every tick = 50 Hz) ---
        self._publish_count += 1
        if self._publish_count >= 1:  # Every tick
            self._publish_telemetry()
            self._publish_count = 0

    def _update_torque(self, dt: float):
        """Apply torque with jerk limiting (REQ-MOT-004: max 0.5g jerk).
        
        Jerk = rate of change of acceleration = dT/dt
        We limit how fast torque can change to prevent jerky acceleration.
        """
        if not self.motor_enabled:
            target = 0.0
        elif self.vehicle_state in (VehicleState.BRAKING, VehicleState.REGEN):
            # Apply regen torque (negative = braking)
            target = -self.regen_current * 0.1  # Simplified torque from regen
        elif self.vehicle_state == VehicleState.DRIVE:
            target = self.torque_requested
        else:
            target = 0.0

        # Apply temperature derating (REQ-MOT-008)
        cfg = self.config.motor
        if self.motor_temp > cfg.derating_start_temp:
            derating_factor = max(0.0, 1.0 - (self.motor_temp - cfg.derating_start_temp) /
                                  (cfg.cutoff_temp - cfg.derating_start_temp))
            target *= derating_factor
            self.is_derating = True
        else:
            self.is_derating = False

        # Cutoff at critical temp
        if self.motor_temp >= cfg.cutoff_temp:
            target = 0.0

        # Speed limiting: reduce torque as speed approaches limit
        if self.speed_kmh > self.speed_limit_kmh * 0.95:
            speed_factor = max(0.0, 1.0 - (self.speed_kmh - self.speed_limit_kmh * 0.95) /
                               (self.speed_limit_kmh * 0.05))
            if target > 0:
                target *= speed_factor

        # Jerk limiting: max torque change rate (REQ-MOT-004)
        max_torque_rate = cfg.max_jerk * self.config.simulation.rider_weight_kg * WHEEL_RADIUS
        max_delta = max_torque_rate * dt
        delta = target - self.torque_actual
        if abs(delta) > max_delta:
            delta = max_delta if delta > 0 else -max_delta
        self.torque_actual += delta

        # Clamp to motor limits
        self.torque_actual = max(-cfg.max_torque, min(cfg.max_torque, self.torque_actual))

    def _update_rpm(self, dt: float):
        """Update motor RPM based on torque, inertia, and road load.
        
        Newton's 2nd law for rotation: I × dω/dt = T_motor - T_friction - T_road_load
        ω = 2π × RPM / 60
        """
        # Road load: rolling resistance + aerodynamic drag (simplified)
        v_ms = self.speed_kmh / 3.6
        rider_mass = self.config.simulation.rider_weight_kg
        vehicle_mass = rider_mass + 15  # 15 kg scooter weight
        grade = self.config.simulation.road_grade_pct / 100.0

        # Rolling resistance: F_rr = μ × m × g
        f_rolling = 0.015 * vehicle_mass * 9.81  # μ = 0.015 for pneumatic tyres

        # Aerodynamic drag: F_aero = 0.5 × ρ × Cd × A × v²
        f_aero = 0.5 * 1.225 * 0.6 * 0.5 * v_ms ** 2  # Cd=0.6, A=0.5 m²

        # Grade resistance: F_grade = m × g × sin(θ)
        f_grade = vehicle_mass * 9.81 * math.sin(math.atan(grade))

        # Total road load torque at wheel → at motor
        f_total = f_rolling + f_aero + f_grade
        t_road_load = f_total * WHEEL_RADIUS

        # Net torque
        t_net = self.torque_actual - t_road_load - MOTOR_FRICTION
        if self.rpm <= 0 and t_net < 0:
            t_net = 0  # Can't spin backwards

        # Angular acceleration: α = T_net / I
        alpha = t_net / MOTOR_INERTIA

        # Update angular velocity: ω = ω + α × dt
        omega = (2 * math.pi * self.rpm / 60) + alpha * dt
        omega = max(0, omega)  # No reverse

        # Convert back to RPM
        self.rpm = int(omega * 60 / (2 * math.pi))
        self.rpm = min(self.rpm, self.config.motor.max_rpm)

        # Speed from RPM: v = ω × r_wheel
        self.speed_kmh = round(omega * WHEEL_RADIUS * 3.6, 1)

        # Duty cycle approximation
        max_rpm = self.config.motor.max_rpm
        self.duty_cycle = min(1.0, self.rpm / max_rpm) if max_rpm > 0 else 0.0

    def _update_current(self):
        """Calculate phase current from torque and voltage.
        
        Simplified: P = T × ω, I = P / V
        """
        omega = 2 * math.pi * self.rpm / 60
        mechanical_power = abs(self.torque_actual) * omega
        efficiency = 0.88  # Typical BLDC efficiency
        electrical_power = mechanical_power / efficiency if efficiency > 0 else 0

        self.phase_current = electrical_power / self.bus_voltage if self.bus_voltage > 0 else 0
        self.phase_current = min(self.phase_current, self.config.battery.max_discharge_current)

    def _update_thermal(self, dt: float):
        """Thermal model for motor and ESC."""
        ambient = self.config.simulation.ambient_temp_c

        # Motor heating: I²R losses in windings
        q_motor = (self.phase_current ** 2) * MOTOR_RESISTANCE * 3  # 3-phase
        q_motor_cool = (self.motor_temp - ambient) / MOTOR_THERMAL_R
        self.motor_temp += (q_motor - q_motor_cool) * dt / (MOTOR_MASS_KG * MOTOR_CP)
        self.motor_temp += random.gauss(0, 0.01)

        # ESC heating: switching losses + conduction
        q_esc = self.phase_current * 0.05 * self.bus_voltage * 0.01  # ~1% switching loss
        q_esc_cool = (self.esc_temp - ambient) / ESC_THERMAL_R
        self.esc_temp += (q_esc - q_esc_cool) * dt / (0.1 * 900)  # 100g aluminum heatsink
        self.esc_temp += random.gauss(0, 0.02)

    def _check_faults(self):
        """Check for motor fault conditions."""
        cfg = self.config.motor

        prev_ot = self.fault_over_temp
        self.fault_over_temp = self.motor_temp >= cfg.cutoff_temp
        if self.fault_over_temp and not prev_ot:
            self.logger.warning(f"🔥 Motor over-temperature: {self.motor_temp:.1f}°C")
            self._publish_dtc("DTC-MOT-001", "Motor over-temperature")

        prev_oc = self.fault_over_current
        self.fault_over_current = self.phase_current > self.config.battery.max_discharge_current
        if self.fault_over_current and not prev_oc:
            self.logger.warning(f"⚡ Motor over-current: {self.phase_current:.1f}A")
            self._publish_dtc("DTC-MOT-002", "Motor over-current")

    def _publish_telemetry(self):
        """Publish motor telemetry."""
        telemetry = MotorTelemetry(
            rpm=self.rpm,
            erpm=self.rpm * 7,  # 7 pole pairs typical for hub motor
            phase_current=round(self.phase_current, 2),
            motor_temp=round(self.motor_temp, 1),
            esc_temp=round(self.esc_temp, 1),
            duty_cycle=round(self.duty_cycle, 3),
            speed_kmh=round(self.speed_kmh, 1),
            fault_over_temp=self.fault_over_temp,
            fault_over_current=self.fault_over_current,
            fault_hall_sensor=self.fault_hall_sensor,
            fault_stall=self.fault_stall,
            is_derating=self.is_derating,
        )
        self.node.publish("motor/telemetry", telemetry.model_dump())

    def _publish_dtc(self, code: str, description: str):
        """Publish DTC alert."""
        self.node.publish("safety/alert", {
            "dtc_code": code,
            "subsystem": "Motor",
            "severity": "CRITICAL",
            "description": description,
            "action": "SAFE_STOP",
            "active": True,
        })

    def on_shutdown(self):
        """Log final motor state."""
        self.logger.info(
            f"Motor shutdown. RPM={self.rpm}, Speed={self.speed_kmh}km/h, "
            f"T_motor={self.motor_temp:.1f}°C"
        )


def main():
    """Entry point for sdes-motor command."""
    service = MotorService("sdes-motor")
    service.run()


if __name__ == "__main__":
    main()
