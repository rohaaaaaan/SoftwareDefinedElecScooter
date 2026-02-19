"""
SDES Config Loader — Load and validate scooter configuration
==============================================================
Loads the scooter_config.yaml and provides typed access to all parameters.
This is the single source of truth for vehicle calibration.

Usage:
    from sdes.core.config import load_config
    config = load_config()
    max_speed = config["motor"]["speed_modes"]["SPORT"]["max_speed_kmh"]

Or with the typed wrapper:
    from sdes.core.config import ScooterConfig
    cfg = ScooterConfig.load()
    print(cfg.battery.pack_overtemp)  # 60.0
"""

import os
import logging
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger("sdes.config")

# Default config file location
DEFAULT_CONFIG_PATH = Path(__file__).parent.parent.parent.parent / "config" / "scooter_config.yaml"


# =============================================================================
# Typed Configuration Models
# =============================================================================

class BatteryConfig(BaseModel):
    """Battery system configuration."""
    cell_type: str = "Samsung 35E"
    configuration: str = "10S3P"
    nominal_voltage: float = 36.0
    max_voltage: float = 42.0
    min_voltage: float = 30.0
    capacity_ah: float = 10.5
    capacity_wh: float = 378.0
    max_discharge_current: float = 30.0
    max_charge_current: float = 2.0
    cell_overvoltage: float = 4.25
    cell_undervoltage: float = 2.80
    cell_balance_threshold: float = 0.050
    pack_overtemp: float = 60.0
    pack_derating_temp: float = 50.0
    short_circuit_response_ms: int = 10
    soc_warning: int = 15
    soc_critical: int = 5
    soc_regen_disable: int = 95


class SpeedModeConfig(BaseModel):
    """Individual speed mode settings."""
    max_speed_kmh: int
    power_limit_pct: int
    regen_strength: str


class RegenCurrentConfig(BaseModel):
    """Regen current settings per level."""
    LOW: float = 5.0
    MEDIUM: float = 10.0
    HIGH: float = 15.0


class MotorConfig(BaseModel):
    """Motor system configuration."""
    type: str = "BLDC Hub"
    rated_power: int = 350
    peak_power: int = 700
    peak_duration: int = 10
    motor_kv: int = 16
    max_torque: float = 18.0
    max_rpm: int = 600
    esc_protocol: str = "UART"
    esc_baud_rate: int = 115200
    torque_response_time_ms: int = 50
    max_jerk: float = 0.5
    speed_modes: dict[str, SpeedModeConfig] = {}
    derating_start_temp: float = 80.0
    cutoff_temp: float = 120.0
    regen_current: RegenCurrentConfig = RegenCurrentConfig()


class SteeringConfig(BaseModel):
    """Steering/input system configuration."""
    max_angle: float = 45.0
    throttle_min_voltage: float = 0.5
    throttle_max_voltage: float = 3.0
    throttle_fault_voltage: float = 0.0
    throttle_dual_adc_tolerance: int = 10
    sharp_turn_angle: float = 30.0
    sharp_turn_speed_limit: float = 10.0


class BrakeConfig(BaseModel):
    """Brake system configuration."""
    front_type: str = "Disc_120mm"
    rear_type: str = "Regenerative"
    brake_light_delay_ms: int = 100
    hard_brake_threshold: float = 3.0
    plausibility_timeout_ms: int = 500


class TyreConfig(BaseModel):
    """Tyre/wheel system configuration."""
    size: str = "10x2.5"
    circumference_m: float = 0.785
    front_nominal_psi: float = 48.0
    rear_nominal_psi: float = 52.0
    low_pressure_psi: float = 35.0
    critical_pressure_psi: float = 25.0
    critical_speed_limit_kmh: float = 15.0
    slip_ratio_threshold: float = 0.15
    slip_torque_reduction: float = 0.50


class IPCConfig(BaseModel):
    """IPC/Dashboard configuration."""
    display_refresh_hz: int = 10
    websocket_port: int = 8765
    low_battery_beep_interval_s: int = 30
    auto_headlight_lux: int = 200


class SuspensionConfig(BaseModel):
    """Suspension system configuration."""
    front_travel_mm: int = 30
    rear_travel_mm: int = 25
    rough_road_threshold_g: float = 2.0
    sensing_rate_hz: int = 10


class VCUConfig(BaseModel):
    """VCU configuration."""
    watchdog_timeout_ms: int = 200
    service_health_timeout_ms: int = 500
    auto_sleep_timeout_s: int = 300
    self_test_timeout_s: int = 5


class MessageBusConfig(BaseModel):
    """Message bus configuration."""
    transport: str = "tcp"
    host: str = "127.0.0.1"
    pub_port: int = 5555
    sub_port: int = 5556
    heartbeat_interval_ms: int = 100
    message_max_age_ms: int = 200


class SimulationConfig(BaseModel):
    """Simulation mode configuration."""
    enabled: bool = True
    tick_rate_hz: int = 50
    initial_soc: float = 85.0
    rider_weight_kg: float = 75.0
    road_grade_pct: float = 0.0
    ambient_temp_c: float = 25.0
    wind_speed_kmh: float = 0.0


class TelemetryConfig(BaseModel):
    """Telemetry / data logging configuration (REQ-VCU-006)."""
    log_directory: str = "/var/log/sdes"
    log_format: str = "json"              # json or csv
    max_file_size_mb: int = 10
    log_topics: list[str] = [
        "battery/status",
        "motor/telemetry",
        "vehicle/state",
        "safety/alert",
    ]


class VehicleInfo(BaseModel):
    """Vehicle identification."""
    name: str = "SDES Alpha"
    model: str = "A1"
    serial: str = "SDES-2026-0001"
    region: str = "EU"


class ScooterConfig(BaseModel):
    """Root configuration model for the entire scooter."""
    vehicle: VehicleInfo = VehicleInfo()
    battery: BatteryConfig = BatteryConfig()
    motor: MotorConfig = MotorConfig()
    steering: SteeringConfig = SteeringConfig()
    brake: BrakeConfig = BrakeConfig()
    tyre: TyreConfig = TyreConfig()
    ipc: IPCConfig = IPCConfig()
    suspension: SuspensionConfig = SuspensionConfig()
    vcu: VCUConfig = VCUConfig()
    message_bus: MessageBusConfig = MessageBusConfig()
    simulation: SimulationConfig = SimulationConfig()
    telemetry: TelemetryConfig = TelemetryConfig()

    @classmethod
    def load(cls, config_path: Optional[str] = None) -> "ScooterConfig":
        """Load configuration from YAML file.
        
        Args:
            config_path: Path to YAML config. If None, uses default location.
                        Can also be set via SDES_CONFIG env var.
        
        Returns:
            Validated ScooterConfig instance.
        """
        if config_path is None:
            config_path = os.environ.get("SDES_CONFIG", str(DEFAULT_CONFIG_PATH))

        path = Path(config_path)
        if not path.exists():
            logger.warning(f"Config file not found: {path}. Using defaults.")
            return cls()

        logger.info(f"Loading config from: {path}")
        with open(path, "r") as f:
            raw = yaml.safe_load(f)

        # Handle nested speed_modes parsing
        if "motor" in raw and "speed_modes" in raw["motor"]:
            for mode_name, mode_data in raw["motor"]["speed_modes"].items():
                raw["motor"]["speed_modes"][mode_name] = SpeedModeConfig(**mode_data)

        if "motor" in raw and "regen_current" in raw["motor"]:
            raw["motor"]["regen_current"] = RegenCurrentConfig(**raw["motor"]["regen_current"])

        config = cls(**raw)
        logger.info(
            f"Config loaded: {config.vehicle.name} "
            f"({config.vehicle.region} region, "
            f"sim={'ON' if config.simulation.enabled else 'OFF'})"
        )
        return config


# =============================================================================
# Convenience function
# =============================================================================

def load_config(config_path: Optional[str] = None) -> ScooterConfig:
    """Load the scooter configuration (convenience wrapper).
    
    Usage:
        from sdes.core.config import load_config
        cfg = load_config()
        print(cfg.battery.pack_overtemp)  # 60.0
    """
    return ScooterConfig.load(config_path)


# Quick test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cfg = load_config()
    print(f"Vehicle: {cfg.vehicle.name}")
    print(f"Battery: {cfg.battery.configuration} ({cfg.battery.capacity_wh}Wh)")
    print(f"Motor: {cfg.motor.rated_power}W ({cfg.motor.type})")
    print(f"Region: {cfg.vehicle.region}")
    print(f"Simulation: {'Enabled' if cfg.simulation.enabled else 'Disabled'}")
