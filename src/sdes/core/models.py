"""
SDES Data Models — Pydantic models for all message bus payloads
================================================================
These models define the exact data structures exchanged between services.
Each model maps to a ZeroMQ topic and is traced to the Systems Decomposition.

Using Pydantic gives us:
- Runtime validation (catch data errors immediately)
- Type hints (IDE support + documentation)
- JSON serialization (for message bus and logging)
- Schema generation (for API docs)

Ref: SDES-SDD-001 Section 6 (Message Bus Topics)
Ref: SDES-REQ-001 (Requirements Specification)
"""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# =============================================================================
# Enumerations
# =============================================================================

class VehicleState(str, Enum):
    """Vehicle state machine states (SDES-SDD-001 Section 7)."""
    OFF = "OFF"
    INIT = "INIT"
    SELF_TEST = "SELF_TEST"
    READY = "READY"
    DRIVE = "DRIVE"
    BRAKING = "BRAKING"
    REGEN = "REGEN"
    FAULT = "FAULT"
    SAFE_STOP = "SAFE_STOP"


class DriveMode(str, Enum):
    """Drive mode selection (REQ-MOT-005, REQ-IPC-004)."""
    ECO = "ECO"
    NORMAL = "NORMAL"
    SPORT = "SPORT"


class RegenStrength(str, Enum):
    """Regenerative braking strength levels."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class AlertSeverity(str, Enum):
    """DTC severity levels (SDES-SA-001 Section 7)."""
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class BrakeLightState(str, Enum):
    """Brake light states (REQ-BRK-004)."""
    OFF = "OFF"
    ON = "ON"
    FLASH = "FLASH"


# =============================================================================
# Topic: battery/status (10 Hz) — Published by BMS
# =============================================================================

class CellVoltages(BaseModel):
    """Individual cell voltages for a 10S pack."""
    cells: list[float] = Field(
        ...,
        min_length=10,
        max_length=10,
        description="Voltage of each cell in series (V)",
    )

    @property
    def max_cell(self) -> float:
        return max(self.cells)

    @property
    def min_cell(self) -> float:
        return min(self.cells)

    @property
    def delta(self) -> float:
        """Max cell imbalance in volts."""
        return self.max_cell - self.min_cell


class BatteryStatus(BaseModel):
    """Battery system telemetry (Topic: battery/status).
    
    Published by: sdes-bms at 10 Hz
    Consumed by: sdes-vcu, sdes-ipc, sdes-motor
    Traces to: IF-BAT-01, REQ-BAT-002, REQ-BAT-003
    """
    soc: float = Field(..., ge=0, le=100, description="State of Charge (%)")
    soh: float = Field(100.0, ge=0, le=100, description="State of Health (%)")
    pack_voltage: float = Field(..., ge=0, le=50, description="Total pack voltage (V)")
    pack_current: float = Field(..., description="Pack current (A), positive=discharge")
    temperatures: list[float] = Field(
        ...,
        min_length=1,
        max_length=4,
        description="Temperature readings from sensors (°C)",
    )
    cell_voltages: Optional[CellVoltages] = Field(
        None, description="Per-cell voltages (detailed diagnostics)"
    )
    is_charging: bool = Field(False, description="Charger connected and active")
    charge_cycles: int = Field(0, ge=0, description="Lifetime charge cycle count")

    # Fault flags
    fault_overvoltage: bool = False
    fault_undervoltage: bool = False
    fault_overtemp: bool = False
    fault_overcurrent: bool = False
    fault_short_circuit: bool = False

    @property
    def max_temp(self) -> float:
        return max(self.temperatures)

    @property
    def has_fault(self) -> bool:
        return any([
            self.fault_overvoltage,
            self.fault_undervoltage,
            self.fault_overtemp,
            self.fault_overcurrent,
            self.fault_short_circuit,
        ])


# =============================================================================
# Topic: motor/telemetry (50 Hz) — Published by Motor Controller
# =============================================================================

class MotorTelemetry(BaseModel):
    """Motor system telemetry (Topic: motor/telemetry).
    
    Published by: sdes-motor at 50 Hz
    Consumed by: sdes-vcu, sdes-ipc
    Traces to: IF-MOT-02, REQ-MOT-010
    """
    rpm: int = Field(..., ge=0, description="Motor RPM")
    erpm: int = Field(0, ge=0, description="Electrical RPM (for diagnostics)")
    phase_current: float = Field(..., ge=0, description="Phase current draw (A)")
    motor_temp: float = Field(..., description="Motor winding temperature (°C)")
    esc_temp: float = Field(25.0, description="ESC board temperature (°C)")
    duty_cycle: float = Field(0.0, ge=0, le=1.0, description="PWM duty cycle (0-1)")
    speed_kmh: float = Field(0.0, ge=0, description="Derived speed (km/h)")

    # Fault flags
    fault_over_temp: bool = False
    fault_over_current: bool = False
    fault_hall_sensor: bool = False
    fault_stall: bool = False
    is_derating: bool = False

    @property
    def has_fault(self) -> bool:
        return any([
            self.fault_over_temp,
            self.fault_over_current,
            self.fault_hall_sensor,
            self.fault_stall,
        ])


# =============================================================================
# Topic: motor/command (50 Hz) — Published by VCU
# =============================================================================

class MotorCommand(BaseModel):
    """Motor control command (Topic: motor/command).
    
    Published by: sdes-vcu at 50 Hz
    Consumed by: sdes-motor
    Traces to: IF-MOT-01
    """
    torque_nm: float = Field(0.0, description="Requested torque (Nm)")
    speed_limit_kmh: float = Field(25.0, ge=0, description="Current speed limit (km/h)")
    regen_current: float = Field(0.0, ge=0, description="Regen braking current (A)")
    enable: bool = Field(True, description="Motor enable/disable")
    drive_mode: DriveMode = Field(DriveMode.NORMAL, description="Active drive mode")


# =============================================================================
# Topic: steering/input (50 Hz) — Published by Steering Service
# =============================================================================

class SteeringInput(BaseModel):
    """Rider input data (Topic: steering/input).
    
    Published by: sdes-steering at 50 Hz
    Consumed by: sdes-vcu
    Traces to: IF-STR-01 through IF-STR-04
    """
    throttle_pct: float = Field(0.0, ge=0, le=100, description="Throttle position (%)")
    brake_left_pct: float = Field(0.0, ge=0, le=100, description="Left brake lever (rear/regen) %")
    brake_right_pct: float = Field(0.0, ge=0, le=100, description="Right brake lever (front/disc) %")
    steering_angle: float = Field(0.0, ge=-45, le=45, description="Handlebar angle (degrees)")
    is_folded: bool = Field(False, description="Fold sensor state")

    # Validation flags
    throttle_valid: bool = Field(True, description="Throttle signal within valid range")
    throttle_adc1: float = Field(0.0, description="Throttle ADC channel 1 (V)")
    throttle_adc2: float = Field(0.0, description="Throttle ADC channel 2 (V)")

    @property
    def any_brake(self) -> bool:
        """Is any brake lever pressed?"""
        return self.brake_left_pct > 5 or self.brake_right_pct > 5

    @property
    def max_brake(self) -> float:
        """Maximum brake input from either lever."""
        return max(self.brake_left_pct, self.brake_right_pct)


# =============================================================================
# Topic: brake/command — Published by VCU
# =============================================================================

class BrakeCommand(BaseModel):
    """Brake control command (Topic: brake/command).
    
    Published by: sdes-vcu
    Consumed by: sdes-motor (regen), sdes-brake (light)
    Traces to: IF-BRK-02, IF-BRK-03
    """
    regen_torque_nm: float = Field(0.0, ge=0, description="Regen braking torque (Nm)")
    brake_light: BrakeLightState = Field(BrakeLightState.OFF)


# =============================================================================
# Topic: tyre/status (50 Hz) — Published by Tyre Service
# =============================================================================

class TyreStatus(BaseModel):
    """Tyre/wheel telemetry (Topic: tyre/status).
    
    Published by: sdes-tyre at 50 Hz (speed), 0.2 Hz (pressure)
    Consumed by: sdes-vcu, sdes-ipc
    Traces to: IF-TYR-01 through IF-TYR-03
    """
    front_speed_kmh: float = Field(0.0, ge=0, description="Front wheel speed (km/h)")
    rear_speed_kmh: float = Field(0.0, ge=0, description="Rear wheel speed (km/h)")
    vehicle_speed_kmh: float = Field(0.0, ge=0, description="Averaged vehicle speed (km/h)")
    front_pressure_psi: float = Field(48.0, ge=0, description="Front tyre pressure (PSI)")
    rear_pressure_psi: float = Field(52.0, ge=0, description="Rear tyre pressure (PSI)")
    odometer_km: float = Field(0.0, ge=0, description="Cumulative distance (km)")
    trip_km: float = Field(0.0, ge=0, description="Trip distance (km)")
    slip_ratio: float = Field(0.0, ge=-1, le=1, description="Wheel slip ratio")

    # Fault flags
    low_pressure_front: bool = False
    low_pressure_rear: bool = False
    wheel_slip_detected: bool = False


# =============================================================================
# Topic: suspension/status (10 Hz) — Published by Suspension Service
# =============================================================================

class SuspensionStatus(BaseModel):
    """Suspension telemetry (Topic: suspension/status).
    
    Published by: sdes-suspension at 10 Hz
    Consumed by: sdes-vcu
    Traces to: IF-SUS-01, IF-SUS-02
    """
    front_displacement_mm: float = Field(0.0, ge=0, le=30, description="Front fork displacement (mm)")
    rear_displacement_mm: float = Field(0.0, ge=0, le=25, description="Rear suspension displacement (mm)")
    vibration_g: float = Field(0.0, ge=0, description="Vibration amplitude (g RMS)")
    rough_road_detected: bool = Field(False, description="Rough road flag (vibration > threshold)")


# =============================================================================
# Topic: vehicle/state — Published by VCU
# =============================================================================

class VehicleStateMsg(BaseModel):
    """Vehicle state broadcast (Topic: vehicle/state).
    
    Published by: sdes-vcu on state transitions
    Consumed by: all services
    Traces to: REQ-VEH-006
    """
    state: VehicleState = Field(..., description="Current vehicle state")
    previous_state: VehicleState = Field(VehicleState.OFF, description="Previous state")
    drive_mode: DriveMode = Field(DriveMode.NORMAL, description="Active drive mode")
    uptime_seconds: float = Field(0.0, description="Time since power on (s)")


# =============================================================================
# Topic: safety/alert — Published by Safety Manager
# =============================================================================

class SafetyAlert(BaseModel):
    """Safety alert / DTC (Topic: safety/alert).
    
    Published by: sdes-vcu (safety manager)
    Consumed by: sdes-ipc, telemetry logger
    Traces to: SDES-SA-001 Section 7 (DTC Catalog)
    """
    dtc_code: str = Field(..., description="Diagnostic Trouble Code (e.g., DTC-BAT-003)")
    subsystem: str = Field(..., description="Originating subsystem (e.g., Battery)")
    severity: AlertSeverity = Field(..., description="Alert severity level")
    description: str = Field(..., description="Human-readable description")
    action: str = Field("", description="Recommended action (e.g., SAFE_STOP)")
    active: bool = Field(True, description="True if fault is currently active")


# =============================================================================
# Topic: ipc/display (10 Hz) — Published by VCU
# =============================================================================

class DashboardData(BaseModel):
    """Aggregated data for dashboard display (Topic: ipc/display).
    
    Published by: sdes-vcu at 10 Hz
    Consumed by: sdes-ipc (web dashboard)
    Traces to: IF-IPC-01, REQ-IPC-001
    """
    # Primary display
    speed_kmh: float = Field(0.0, ge=0, description="Current speed")
    battery_soc: float = Field(0.0, ge=0, le=100, description="Battery SOC %")
    range_km: float = Field(0.0, ge=0, description="Estimated remaining range")
    drive_mode: DriveMode = Field(DriveMode.NORMAL)
    trip_km: float = Field(0.0, ge=0, description="Trip distance")
    odometer_km: float = Field(0.0, ge=0, description="Total distance")
    vehicle_state: VehicleState = Field(VehicleState.OFF)

    # Motor info
    motor_temp: float = Field(25.0, description="Motor temperature (°C)")
    motor_power_w: float = Field(0.0, description="Current motor power draw (W)")

    # Battery info
    battery_voltage: float = Field(36.0, description="Pack voltage (V)")
    battery_current: float = Field(0.0, description="Pack current (A)")
    battery_temp: float = Field(25.0, description="Battery max temp (°C)")
    is_charging: bool = False

    # Tyre info
    front_pressure: float = Field(48.0, description="Front tyre PSI")
    rear_pressure: float = Field(52.0, description="Rear tyre PSI")

    # Warnings
    warnings: list[str] = Field(default_factory=list, description="Active warning codes")
    active_dtcs: list[str] = Field(default_factory=list, description="Active DTC codes")


# =============================================================================
# Topic: ipc/input — Published by IPC
# =============================================================================

class IPCInput(BaseModel):
    """Rider input from dashboard buttons (Topic: ipc/input).
    
    Published by: sdes-ipc (web dashboard)
    Consumed by: sdes-vcu
    Traces to: IF-IPC-02, REQ-IPC-004
    """
    action: str = Field(..., description="Button action: mode_change, power, trip_reset, headlight")
    value: Optional[str] = Field(None, description="Optional value for the action")
