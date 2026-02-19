"""
Integration Tests — Configuration
====================================
Tests config loading, validation, defaults, and environment variable override.

Ref: SDES-SDD-001 Section 5 (Configuration Management)
"""

import os
import pytest

from sdes.core.config import ScooterConfig, load_config, DEFAULT_CONFIG_PATH


class TestDefaultConfig:
    """Test that ScooterConfig works with pure defaults (no YAML)."""

    def test_default_config_creates_successfully(self):
        """ScooterConfig() should create a valid instance with defaults."""
        cfg = ScooterConfig()
        assert cfg.vehicle.name == "SDES Alpha"
        assert cfg.battery.nominal_voltage == 36.0
        assert cfg.motor.rated_power == 350

    def test_default_message_bus_config(self):
        """Default bus config should have standard ports."""
        cfg = ScooterConfig()
        assert cfg.message_bus.pub_port == 5555
        assert cfg.message_bus.sub_port == 5556
        assert cfg.message_bus.transport == "tcp"

    def test_default_vcu_config(self):
        """VCU defaults should match safety doc values."""
        cfg = ScooterConfig()
        assert cfg.vcu.watchdog_timeout_ms == 200
        assert cfg.vcu.self_test_timeout_s == 5

    def test_default_simulation_enabled(self):
        """Simulation should be enabled by default."""
        cfg = ScooterConfig()
        assert cfg.simulation.enabled is True
        assert cfg.simulation.tick_rate_hz == 50

    def test_default_telemetry_config(self):
        """Telemetry defaults should be present."""
        cfg = ScooterConfig()
        assert cfg.telemetry.log_format == "json"
        assert cfg.telemetry.max_file_size_mb == 10
        assert len(cfg.telemetry.log_topics) > 0


class TestYamlConfigLoading:
    """Test loading from the project's YAML config file."""

    def test_yaml_config_loads(self):
        """Load config from the real scooter_config.yaml if it exists."""
        if not DEFAULT_CONFIG_PATH.exists():
            pytest.skip("scooter_config.yaml not found")

        cfg = ScooterConfig.load(str(DEFAULT_CONFIG_PATH))
        assert cfg.vehicle.name is not None
        assert cfg.battery.capacity_wh > 0

    def test_missing_config_uses_defaults(self, tmp_path):
        """If the config file doesn't exist, defaults should be used."""
        cfg = ScooterConfig.load(str(tmp_path / "nonexistent.yaml"))
        assert cfg.vehicle.name == "SDES Alpha"


class TestSpeedModeParsing:
    """Test that speed modes from YAML parse correctly."""

    def test_speed_modes_exist_in_yaml(self):
        """If YAML is available, speed modes should parse into typed objects."""
        if not DEFAULT_CONFIG_PATH.exists():
            pytest.skip("scooter_config.yaml not found")

        cfg = ScooterConfig.load(str(DEFAULT_CONFIG_PATH))

        if cfg.motor.speed_modes:
            for mode_name, mode_cfg in cfg.motor.speed_modes.items():
                assert mode_name in ("ECO", "NORMAL", "SPORT")
                assert mode_cfg.max_speed_kmh > 0
                assert 0 <= mode_cfg.power_limit_pct <= 100


class TestEnvVarOverride:
    """Test SDES_CONFIG environment variable override."""

    def test_env_var_points_to_config(self, tmp_path):
        """SDES_CONFIG env var should override default path."""
        # Write a minimal YAML config
        yaml_content = """
vehicle:
  name: "Test Scooter"
  model: "T1"
battery:
  nominal_voltage: 48.0
"""
        config_file = tmp_path / "test_config.yaml"
        config_file.write_text(yaml_content)

        # Set env var
        old_val = os.environ.get("SDES_CONFIG")
        os.environ["SDES_CONFIG"] = str(config_file)

        try:
            cfg = load_config()
            assert cfg.vehicle.name == "Test Scooter"
            assert cfg.battery.nominal_voltage == 48.0
        finally:
            if old_val is None:
                del os.environ["SDES_CONFIG"]
            else:
                os.environ["SDES_CONFIG"] = old_val
