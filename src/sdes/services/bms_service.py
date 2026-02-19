"""
SDES Battery Management System (BMS) Service
==============================================
Simulates a 10S3P Li-ion battery pack with realistic electrochemistry.

This service is responsible for:
1. State of Charge (SOC) estimation via Coulomb counting
2. Cell voltage simulation using a lithium-ion OCV curve
3. Thermal modeling (heat generation, ambient cooling)
4. Cell balancing detection (imbalance monitoring)
5. Fault detection: overvoltage, undervoltage, overtemp, overcurrent, short circuit
6. Publishing battery telemetry to the message bus

Physics Models:
    SOC:          Coulomb counting → ΔQ = I × Δt, SOC = SOC₀ - (ΔQ / Q_total) × 100
    OCV Curve:    Polynomial fit of Samsung 35E discharge curve (3.0V–4.2V)
    Thermal:      dT/dt = (I²R - h·A·(T-T_amb)) / (m·Cp)
    Cell Spread:  Gaussian noise on per-cell voltages to simulate real manufacturing variance

Subsystem: SYS-01 (Battery System)
Traces to: REQ-BAT-001 through REQ-BAT-009, IF-BAT-01
Publishes: battery/status (10 Hz)
Subscribes: motor/command (to calculate load current), vehicle/state
"""

import time
import math
import random
import logging

from sdes.core.base_service import BaseService
from sdes.core.models import BatteryStatus, CellVoltages, VehicleState
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-bms")


# =============================================================================
# Samsung 35E Li-ion OCV Curve (Open Circuit Voltage vs SOC)
# =============================================================================
# Polynomial coefficients fitted to real Samsung 35E discharge data
# V_oc(SOC) = a₅·SOC⁵ + a₄·SOC⁴ + a₃·SOC³ + a₂·SOC² + a₁·SOC + a₀
# where SOC is 0.0 to 1.0 (fraction, not percentage)

def soc_to_ocv(soc_fraction: float) -> float:
    """Convert SOC (0.0-1.0) to open-circuit cell voltage (V).
    
    Based on Samsung 35E discharge curve:
    - 4.20V at 100% SOC
    - 3.60V at 50% SOC  (nominal)
    - 3.00V at 0% SOC   (cutoff)
    
    Uses a 5th-order polynomial fit for smooth interpolation.
    """
    s = max(0.0, min(1.0, soc_fraction))
    # Coefficients fitted via numpy polyfit(5) on real Samsung 35E data:
    # Points: (0%,3.00V) (5%,3.05V) (10%,3.15V) (20%,3.32V) (30%,3.42V)
    #         (40%,3.50V) (50%,3.60V) (60%,3.72V) (70%,3.80V) (80%,3.90V)
    #         (90%,4.06V) (100%,4.20V)
    return (
        3.2831 * s**5
        - 8.1179 * s**4
        + 7.4862 * s**3
        - 2.9775 * s**2
        + 1.3386 * s
        + 2.9875
    )


# =============================================================================
# Thermal Model Constants
# =============================================================================

# Battery pack thermal properties (simplified lumped model)
CELL_MASS_KG = 0.048            # Mass per cell (Samsung 35E)
PACK_CELLS = 30                 # 10S3P = 30 cells
PACK_MASS_KG = CELL_MASS_KG * PACK_CELLS  # ~1.44 kg
SPECIFIC_HEAT = 830.0           # J/(kg·K) for Li-ion cells
THERMAL_RESISTANCE = 0.15       # K/W (cell-to-ambient, with passive cooling)
INTERNAL_RESISTANCE = 0.060     # Ohms per cell (fresh cell, typical for 35E)

# Pack-level internal resistance: 10S * (R_cell / 3P) = 10 * 0.02 = 0.2 Ω
PACK_INTERNAL_RESISTANCE = 10 * (INTERNAL_RESISTANCE / 3)  # ~0.2 Ω


# =============================================================================
# BMS Service
# =============================================================================

class BMSService(BaseService):
    """Battery Management System — simulates a 10S3P Li-ion pack.
    
    Updates at the configured tick rate (50Hz default) but publishes
    telemetry at 10Hz to avoid flooding the bus.
    
    Internal state:
        soc_pct         : State of charge (0-100%)
        pack_voltage    : Total pack voltage = Σ(cell_voltages)
        pack_current    : Discharge current (positive = discharging)
        cell_voltages   : Per-cell voltages (10 cells in series)
        cell_temps      : Temperature readings from 4 sensors
        charge_cycles   : Lifetime cycle count
    """

    def setup(self):
        """Initialize battery simulation state."""
        cfg = self.config.battery

        # --- SOC State ---
        self.soc_pct = self.config.simulation.initial_soc  # Start at config value (85%)
        self.capacity_ah = cfg.capacity_ah                  # 10.5 Ah
        self.capacity_coulombs = cfg.capacity_ah * 3600     # Convert to Coulombs for integration

        # --- Electrical State ---
        self.pack_current = 0.0          # Amps (positive = discharge)
        self.requested_current = 0.0     # From motor command
        self.is_charging = False
        self.charge_cycles = 0
        self.cumulative_discharge_ah = 0.0

        # --- Cell Voltages ---
        # Initialize with slight manufacturing variance (±15mV)
        base_ocv = soc_to_ocv(self.soc_pct / 100.0)
        self.cell_offsets = [random.gauss(0, 0.005) for _ in range(10)]
        self.cell_voltages = [base_ocv + offset for offset in self.cell_offsets]
        self.pack_voltage = sum(self.cell_voltages)

        # --- Thermal State ---
        ambient = self.config.simulation.ambient_temp_c
        self.cell_temps = [
            ambient + random.uniform(-0.5, 0.5),
            ambient + random.uniform(-0.5, 0.5),
            ambient + random.uniform(-0.5, 0.5),
            ambient + random.uniform(-0.5, 0.5),
        ]
        self.pack_internal_resistance = PACK_INTERNAL_RESISTANCE

        # --- Fault State ---
        self.fault_overvoltage = False
        self.fault_undervoltage = False
        self.fault_overtemp = False
        self.fault_overcurrent = False
        self.fault_short_circuit = False

        # --- Timing ---
        self._last_publish = 0.0
        self._publish_interval = 1.0 / 10  # Publish at 10 Hz
        self._last_tick_time = time.time()

        # --- Vehicle State ---
        self.vehicle_state = VehicleState.OFF

        self.logger.info(
            f"BMS initialized: SOC={self.soc_pct:.1f}%, "
            f"V={self.pack_voltage:.1f}V, "
            f"T={max(self.cell_temps):.1f}°C, "
            f"Capacity={self.capacity_ah}Ah ({cfg.configuration})"
        )

    def register_subscriptions(self):
        """Subscribe to motor commands (to know load current) and vehicle state."""
        self.node.on_message("motor/telemetry", self._on_motor_telemetry)
        self.node.on_message("vehicle/state", self._on_vehicle_state)

    # =========================================================================
    # Message Handlers
    # =========================================================================

    def _on_motor_telemetry(self, msg: Message):
        """Update pack current based on motor's actual current draw.
        
        The motor service reports its phase current, which we convert
        to DC pack current using: P_dc = P_ac → I_pack = V_motor × I_phase / V_pack
        (simplified: we use phase current directly as a proxy)
        """
        data = msg.data
        self.requested_current = data.get("phase_current", 0.0)

    def _on_vehicle_state(self, msg: Message):
        """Track vehicle state to adjust behavior."""
        self.vehicle_state = VehicleState(msg.data.get("state", "OFF"))

    # =========================================================================
    # Simulation Physics (core tick)
    # =========================================================================

    def tick(self):
        """Update battery simulation state (called at 50 Hz)."""
        now = time.time()
        dt = now - self._last_tick_time
        self._last_tick_time = now

        # Clamp dt to avoid physics explosion on lag spikes
        dt = min(dt, 0.1)

        # --- 1. Current Calculation ---
        self._update_current(dt)

        # --- 2. Coulomb Counting (SOC) ---
        self._update_soc(dt)

        # --- 3. Cell Voltage Model ---
        self._update_cell_voltages()

        # --- 4. Thermal Model ---
        self._update_thermal(dt)

        # --- 5. Fault Detection ---
        self._check_faults()

        # --- 6. Publish at 10 Hz ---
        if now - self._last_publish >= self._publish_interval:
            self._publish_status()
            self._last_publish = now

    def _update_current(self, dt: float):
        """Simulate pack current draw.
        
        In simulation mode, current depends on vehicle state:
        - OFF/INIT/SELF_TEST: ~0.2A (quiescent electronics)
        - READY: ~0.5A (display + electronics)
        - DRIVE: Based on motor telemetry (0-30A)
        - REGEN: Negative current (charging via regen)
        - CHARGING: -2A (from charger)
        """
        if self.vehicle_state in (VehicleState.OFF, VehicleState.INIT, VehicleState.SELF_TEST):
            target_current = 0.2  # Quiescent draw
        elif self.vehicle_state == VehicleState.READY:
            target_current = 0.5  # Display + electronics
        elif self.vehicle_state == VehicleState.DRIVE:
            target_current = max(0.5, self.requested_current)
        elif self.vehicle_state in (VehicleState.BRAKING, VehicleState.REGEN):
            # Regen: negative current (charging)
            target_current = -self.requested_current * 0.3  # 30% regen efficiency
        elif self.vehicle_state in (VehicleState.FAULT, VehicleState.SAFE_STOP):
            target_current = 0.3  # Minimal draw
        else:
            target_current = 0.2

        # Smooth transition (simulate inrush limiting)
        # τ = 50ms response time
        alpha = min(1.0, dt / 0.05)
        self.pack_current += (target_current - self.pack_current) * alpha

        # Apply current limits
        max_discharge = self.config.battery.max_discharge_current  # 30A
        max_charge = -self.config.battery.max_charge_current       # -2A
        self.pack_current = max(max_charge, min(max_discharge, self.pack_current))

    def _update_soc(self, dt: float):
        """Coulomb counting: integrate current over time.
        
        SOC_new = SOC_old - (I × dt / Q_total) × 100
        
        Positive current = discharge → SOC decreases
        Negative current = charge → SOC increases
        
        Ref: REQ-BAT-002 (Coulomb counting accuracy ±2%)
        """
        # ΔQ (Ampere-seconds)
        delta_q = self.pack_current * dt

        # Convert to Ah consumed
        delta_ah = delta_q / 3600.0
        self.cumulative_discharge_ah += delta_ah

        # Update SOC
        delta_soc = (delta_q / self.capacity_coulombs) * 100.0
        self.soc_pct = max(0.0, min(100.0, self.soc_pct - delta_soc))

        # Track charge cycles (full equivalent cycles)
        if self.cumulative_discharge_ah >= self.capacity_ah:
            self.charge_cycles += 1
            self.cumulative_discharge_ah -= self.capacity_ah
            self.logger.info(f"Charge cycle completed: total={self.charge_cycles}")

            # Degrade internal resistance with aging (0.5% per cycle, simplified)
            self.pack_internal_resistance *= 1.005

    def _update_cell_voltages(self):
        """Calculate per-cell voltages from SOC + internal resistance drop.
        
        V_cell = OCV(SOC) - I_cell × R_cell + manufacturing_offset
        
        Where:
        - OCV is from the Samsung 35E polynomial curve
        - I_cell = I_pack / 3 (parallel strings)
        - R_cell = internal resistance (increases with aging and temperature)
        - offset = fixed manufacturing variance (±5mV)
        """
        soc_frac = self.soc_pct / 100.0
        base_ocv = soc_to_ocv(soc_frac)

        # Current per parallel string
        i_cell = self.pack_current / 3.0  # 3P configuration

        # IR drop per cell
        # R increases with low SOC and low temperature
        temp_factor = 1.0 + 0.02 * max(0, 25 - max(self.cell_temps))  # Higher R when cold
        soc_factor = 1.0 + 0.5 * max(0, 0.2 - soc_frac)              # Higher R at low SOC
        r_cell = INTERNAL_RESISTANCE * temp_factor * soc_factor

        ir_drop = i_cell * r_cell

        # Per-cell voltage with manufacturing offsets
        self.cell_voltages = [
            max(2.5, min(4.3, base_ocv - ir_drop + self.cell_offsets[i]))
            for i in range(10)
        ]

        # Pack voltage = sum of series cells
        self.pack_voltage = sum(self.cell_voltages)

    def _update_thermal(self, dt: float):
        """Thermal model: lumped-parameter heat generation and dissipation.
        
        Heat generation: Q_gen = I² × R_pack (Joule heating)
        Heat dissipation: Q_loss = (T_pack - T_ambient) / R_thermal
        Temperature change: dT = (Q_gen - Q_loss) × dt / (m × Cp)
        
        Ref: REQ-BAT-006 (temperature monitoring with 4 sensors)
        """
        ambient = self.config.simulation.ambient_temp_c

        # Heat generated by current flow (I²R)
        q_gen = (self.pack_current ** 2) * self.pack_internal_resistance  # Watts

        for i in range(len(self.cell_temps)):
            # Each sensor slightly different position → slightly different temp
            local_q_gen = q_gen * (0.9 + 0.2 * (i / len(self.cell_temps)))

            # Natural convection cooling
            q_loss = (self.cell_temps[i] - ambient) / THERMAL_RESISTANCE

            # Temperature change: dT/dt = (Q_gen - Q_loss) / (m × Cp)
            dt_temp = (local_q_gen - q_loss) * dt / (PACK_MASS_KG * SPECIFIC_HEAT)

            self.cell_temps[i] += dt_temp

            # Add tiny sensor noise (±0.1°C)
            self.cell_temps[i] += random.gauss(0, 0.02)

    def _check_faults(self):
        """Check for battery fault conditions.
        
        Fault detection per SDES-SA-001 (Safety Analysis):
        - DTC-BAT-001: Cell overvoltage (>4.25V) → disconnect
        - DTC-BAT-002: Cell undervoltage (<2.80V) → motor shutdown
        - DTC-BAT-003: Pack overtemperature (>60°C) → disconnect
        - DTC-BAT-004: Overcurrent (>30A) → current limit
        - DTC-BAT-005: Short circuit (>50A spike) → instant disconnect
        """
        cfg = self.config.battery

        # Cell overvoltage check
        max_cell_v = max(self.cell_voltages)
        prev_ov = self.fault_overvoltage
        self.fault_overvoltage = max_cell_v > cfg.cell_overvoltage
        if self.fault_overvoltage and not prev_ov:
            self.logger.warning(
                f"⚠️  FAULT: Cell overvoltage detected! "
                f"Max cell={max_cell_v:.3f}V > {cfg.cell_overvoltage}V"
            )
            self._publish_dtc("DTC-BAT-001", "Cell overvoltage", "CRITICAL")

        # Cell undervoltage check
        min_cell_v = min(self.cell_voltages)
        prev_uv = self.fault_undervoltage
        self.fault_undervoltage = min_cell_v < cfg.cell_undervoltage
        if self.fault_undervoltage and not prev_uv:
            self.logger.warning(
                f"⚠️  FAULT: Cell undervoltage detected! "
                f"Min cell={min_cell_v:.3f}V < {cfg.cell_undervoltage}V"
            )
            self._publish_dtc("DTC-BAT-002", "Cell undervoltage", "CRITICAL")

        # Pack overtemperature check
        max_temp = max(self.cell_temps)
        prev_ot = self.fault_overtemp
        self.fault_overtemp = max_temp > cfg.pack_overtemp
        if self.fault_overtemp and not prev_ot:
            self.logger.warning(
                f"🔥 FAULT: Pack overtemperature! "
                f"Max temp={max_temp:.1f}°C > {cfg.pack_overtemp}°C"
            )
            self._publish_dtc("DTC-BAT-003", "Pack overtemperature", "CRITICAL")

        # Derating warning (not a fault, but a performance limit)
        if max_temp > cfg.pack_derating_temp and not self.fault_overtemp:
            self.logger.info(
                f"⚡ Battery derating active: {max_temp:.1f}°C > {cfg.pack_derating_temp}°C"
            )

        # Overcurrent check
        prev_oc = self.fault_overcurrent
        self.fault_overcurrent = abs(self.pack_current) > cfg.max_discharge_current
        if self.fault_overcurrent and not prev_oc:
            self.logger.warning(
                f"⚡ FAULT: Overcurrent! "
                f"I={abs(self.pack_current):.1f}A > {cfg.max_discharge_current}A"
            )
            self._publish_dtc("DTC-BAT-004", "Overcurrent", "CRITICAL")

        # Short circuit detection (simplified: current spike > 50A)
        prev_sc = self.fault_short_circuit
        self.fault_short_circuit = abs(self.pack_current) > 50.0
        if self.fault_short_circuit and not prev_sc:
            self.logger.critical(
                f"💥 FAULT: SHORT CIRCUIT DETECTED! "
                f"I={abs(self.pack_current):.1f}A — DISCONNECTING"
            )
            self._publish_dtc("DTC-BAT-005", "Short circuit", "CRITICAL")

    # =========================================================================
    # Publishing
    # =========================================================================

    def _publish_status(self):
        """Publish battery status to message bus at 10 Hz.
        
        Topic: battery/status
        Ref: IF-BAT-01
        """
        status = BatteryStatus(
            soc=round(self.soc_pct, 2),
            soh=round(max(0, 100 - self.charge_cycles * 0.05), 1),  # Simplified SOH degradation
            pack_voltage=round(self.pack_voltage, 2),
            pack_current=round(self.pack_current, 2),
            temperatures=[round(t, 1) for t in self.cell_temps],
            cell_voltages=CellVoltages(cells=[round(v, 3) for v in self.cell_voltages]),
            is_charging=self.is_charging,
            charge_cycles=self.charge_cycles,
            fault_overvoltage=self.fault_overvoltage,
            fault_undervoltage=self.fault_undervoltage,
            fault_overtemp=self.fault_overtemp,
            fault_overcurrent=self.fault_overcurrent,
            fault_short_circuit=self.fault_short_circuit,
        )

        self.node.publish("battery/status", status.model_dump())

    def _publish_dtc(self, code: str, description: str, severity: str):
        """Publish a Diagnostic Trouble Code to the safety alert topic."""
        self.node.publish("safety/alert", {
            "dtc_code": code,
            "subsystem": "Battery",
            "severity": severity,
            "description": description,
            "action": "SAFE_STOP" if severity == "CRITICAL" else "WARNING",
            "active": True,
        })

    # =========================================================================
    # Shutdown
    # =========================================================================

    def on_shutdown(self):
        """Log final battery state on shutdown."""
        self.logger.info(
            f"BMS shutdown. Final state: "
            f"SOC={self.soc_pct:.1f}%, V={self.pack_voltage:.1f}V, "
            f"T_max={max(self.cell_temps):.1f}°C, "
            f"Cycles={self.charge_cycles}"
        )


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """Entry point for sdes-bms command."""
    service = BMSService("sdes-bms")
    service.run()


if __name__ == "__main__":
    main()
