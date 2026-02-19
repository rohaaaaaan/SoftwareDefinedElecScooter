# 🛴 SDES — Systems Decomposition Document

| Document ID | SDES-SDD-001 |
|---|---|
| Version | 1.0 |
| Author | Rohan (Solutions Architect) |
| Date | 2026-02-16 |
| Status | DRAFT |
| Classification | Internal |

---

## 1. Document Purpose

This document defines the **complete systems decomposition** of the Software-Defined Electric Scooter (SDES). It follows ISO 15288 (Systems Engineering) principles to break down the vehicle into subsystems, components, and interfaces.

This is the **first deliverable** in the SA process. Everything else — requirements, architecture, code — flows from this document.

---

## 2. Vehicle Overview

### 2.1 Product Description

| Parameter | Value |
|---|---|
| Vehicle Type | Standing Electric Scooter (Kick-style) |
| Target User | Urban commuter, 18-45 years |
| Max Speed | 25 km/h (EU limit) / 32 km/h (US limit) |
| Range | 30-45 km |
| Battery | 36V 10Ah Li-ion (10S3P, 18650) |  // TODO: Update based on final design
| Motor | 350W BLDC Hub Motor (rear wheel) |
| Brakes | Regenerative (motor) + Mechanical disc (front) | // TODO: Update based on final design
| Steering | Direct handlebar (no power assist) | 
| Suspension | Front fork spring + Rear spring/damper |
| Tyres | 10" Pneumatic, tubeless |
| Weight | ~15 kg |
| IP Rating | IPX5 (rain-resistant) |
| Connectivity | BLE 5.0 + Wi-Fi (optional LTE) |
| OTA Updates | Yes |
| Telemetry | Yes |
| Display | LCD/OLED (10"), 240x240 pixels |
| Charging | DC barrel jack, 42V 2A charger input | //Todo: Update based on final design
| Dimensions | L x W x H: 150 x 150 x 150 mm |


### 2.2 System Context Diagram

```mermaid
graph TB
    subgraph External
        RIDER["🧑 Rider"]
        ROAD["🛣️ Road Surface"]
        CLOUD["☁️ Cloud / OTA Server"]
        PHONE["📱 Smartphone App"]
    end

    subgraph SDES["🛴 SDES Vehicle"]
        VCU["Vehicle Control Unit"]
        BAT["Battery System"]
        MOT["Motor System"]
        BRK["Brake System"]
        STR["Steering System"]
        SUS["Suspension System"]
        TYR["Tyre/Wheel System"]
        IPC["Instrument Panel Cluster"]
        COM["Connectivity Module"]
    end

    RIDER -->|Throttle, Brake Lever, Steering| VCU
    RIDER -->|Weight, Balance| SUS
    ROAD -->|Surface Forces, Bumps| TYR
    ROAD -->|Surface Forces, Bumps| SUS
    CLOUD <-->|OTA Updates, Telemetry| COM
    PHONE <-->|BLE Control, Status| COM

    VCU --> MOT
    VCU --> BRK
    VCU --> IPC
    BAT --> VCU
    BAT --> MOT
    STR --> VCU
    TYR --> VCU
    SUS --> VCU
    COM --> VCU
```

---

## 3. Subsystem Decomposition

### 3.1 Decomposition Tree

```mermaid
graph TD
    SDES["SDES Vehicle System"]

    SDES --> BAT["SYS-01: Battery System"]
    SDES --> MOT["SYS-02: Motor System"]
    SDES --> STR["SYS-03: Steering System"]
    SDES --> BRK["SYS-04: Brake System"]
    SDES --> TYR["SYS-05: Tyre/Wheel System"]
    SDES --> IPC["SYS-06: Instrument Panel Cluster"]
    SDES --> SUS["SYS-07: Suspension System"]
    SDES --> VCU["SYS-08: Vehicle Control Unit"]
    SDES --> COM["SYS-09: Connectivity Module"]
    SDES --> CHG["SYS-10: Charging System"]
    SDES --> FRM["SYS-11: Frame & Chassis"]

    BAT --> BAT1["Battery Pack (Cells)"]
    BAT --> BAT2["BMS (Battery Mgmt System)"]
    BAT --> BAT3["Thermal Management"]
    BAT --> BAT4["Charge Port Interface"]

    MOT --> MOT1["BLDC Hub Motor"]
    MOT --> MOT2["ESC (Motor Controller)"]
    MOT --> MOT3["Hall Sensors"]
    MOT --> MOT4["Motor Temp Sensor"]

    STR --> STR1["Handlebar Assembly"]
    STR --> STR2["Steering Column"]
    STR --> STR3["Steering Angle Sensor"]
    STR --> STR4["Folding Mechanism"]

    BRK --> BRK1["Front Disc Brake (Mechanical)"]
    BRK --> BRK2["Rear Regen Brake (Electronic)"]
    BRK --> BRK3["Brake Lever Sensors"]
    BRK --> BRK4["Brake Light Controller"]

    TYR --> TYR1["Front Tyre + Rim"]
    TYR --> TYR2["Rear Tyre + Rim"]
    TYR --> TYR3["Tyre Pressure Sensors (TPMS)"]
    TYR --> TYR4["Wheel Speed Sensors"]

    IPC --> IPC1["Display Unit (LCD/OLED)"]
    IPC --> IPC2["LED Indicators"]
    IPC --> IPC3["Buzzer/Speaker"]
    IPC --> IPC4["Ambient Light Sensor"]

    SUS --> SUS1["Front Fork (Spring)"]
    SUS --> SUS2["Rear Suspension (Spring/Damper)"]
    SUS --> SUS3["Ride Height Sensor"]

    VCU --> VCU1["Main SoC (Raspberry Pi / i.MX)"]
    VCU --> VCU2["Safety Co-Processor (MCU)"]
    VCU --> VCU3["Power Supply Unit (PSU)"]
    VCU --> VCU4["I/O Expansion Board"]

    COM --> COM1["BLE 5.0 Module"]
    COM --> COM2["Wi-Fi Module"]
    COM --> COM3["GNSS/GPS Module"]
    COM --> COM4["optional: LTE Module"]
```

---

## 4. Detailed Subsystem Specifications

### 4.1 SYS-01: Battery System

| Attribute | Specification |
|---|---|
| **ID** | SYS-01 |
| **Function** | Store and deliver electrical energy to all vehicle systems |
| **ASIL** | ASIL B (Thermal runaway = hazard) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **Battery Pack** | SYS-01-C01 | 10S3P configuration, Samsung 35E cells (18650) | 36V nom, 42V max, 30V min, 10.5Ah, 378Wh |
| **BMS** | SYS-01-C02 | Cell balancing, over-charge/discharge protection, SOC estimation | Per-cell voltage monitor, ±0.5% SOC accuracy, CAN/UART output |
| **Thermal Management** | SYS-01-C03 | NTC thermistors (4x per pack), passive cooling, thermal cutoff | Operating: -10°C to 45°C, Cutoff: 60°C |
| **Charge Port** | SYS-01-C04 | DC barrel jack, 42V 2A charger input | CC-CV charging, 4-5 hour full charge |

#### Functional Breakdown

```
SYS-01: Battery System
├── F-BAT-01: Energy Storage
│   ├── Store energy for 30-45 km range
│   ├── Maintain cell balance within 50mV
│   └── Report SOC to VCU every 100ms
├── F-BAT-02: Protection
│   ├── Over-voltage cutoff (>4.25V/cell)
│   ├── Under-voltage cutoff (<2.8V/cell)
│   ├── Over-current protection (>30A continuous)
│   ├── Over-temperature shutdown (>60°C)
│   └── Short-circuit detection (<10ms response)
├── F-BAT-03: Charging
│   ├── Accept CC-CV charge profile
│   ├── Pre-charge trickle for deeply discharged cells
│   └── Terminate charge at 42V, <100mA taper
└── F-BAT-04: Diagnostics
    ├── Report cell-level voltages
    ├── Report pack current (charge/discharge)
    ├── Report temperature (4 zones)
    ├── Estimate State of Health (SOH)
    └── Log charge cycles for lifetime tracking
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-BAT-01 | BMS | VCU | UART / ZeroMQ | SOC, Voltage, Current, Temp, Faults | 10 Hz |
| IF-BAT-02 | BMS | ESC | Hardware (Relay) | Main contactor ON/OFF | Event |
| IF-BAT-03 | BMS | IPC | via VCU | SOC%, Range estimate, Charging status | 1 Hz |
| IF-BAT-04 | Charger | BMS | Analog (CC-CV) | Charge voltage/current | Continuous |

---

### 4.2 SYS-02: Motor System

| Attribute | Specification |
|---|---|
| **ID** | SYS-02 |
| **Function** | Convert electrical energy to mechanical torque for propulsion |
| **ASIL** | ASIL C (Unintended acceleration = hazard) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **BLDC Hub Motor** | SYS-02-C01 | 350W brushless DC, rear wheel integrated | 36V, KV=16, Max torque 18Nm, Max RPM 600 |
| **ESC (VESC)** | SYS-02-C02 | Open-source FOC controller (VESC 6.x) | 60V/50A rated, UART+CAN, configurable |
| **Hall Sensors** | SYS-02-C03 | 3x Hall-effect sensors in motor stator | Commutation feedback, speed measurement |
| **Motor Temp Sensor** | SYS-02-C04 | NTC thermistor embedded in windings | Derating at 80°C, cutoff at 120°C |

#### Functional Breakdown

```
SYS-02: Motor System
├── F-MOT-01: Propulsion
│   ├── Deliver 350W continuous, 700W peak (10s)
│   ├── Respond to torque request within 50ms
│   ├── Support speed limiting (configurable 15/20/25/32 km/h)
│   └── Smooth startup (no jerk above 0.5g)
├── F-MOT-02: Regenerative Braking
│   ├── Convert kinetic energy to electrical on deceleration
│   ├── Configurable regen strength (Low/Med/High)
│   ├── Disable regen when battery SOC > 95%
│   └── Coordinate with mechanical brake (blended braking)
├── F-MOT-03: Protection
│   ├── Over-temperature derating curve
│   ├── Over-current limiting
│   ├── Stall detection and cutoff
│   └── Phase short detection
└── F-MOT-04: Telemetry
    ├── Report RPM to VCU
    ├── Report motor temperature
    ├── Report phase current draw
    └── Report ERPM (electrical RPM) for diagnostics
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-MOT-01 | VCU | ESC | UART / ZeroMQ | Torque request, Speed limit, Mode | 50 Hz |
| IF-MOT-02 | ESC | VCU | UART / ZeroMQ | RPM, Current, Temp, Faults | 50 Hz |
| IF-MOT-03 | ESC | BMS | Hardware | Regen current feedback | Continuous |
| IF-MOT-04 | Hall Sensors | ESC | Digital | Commutation signals | Per-revolution |

---

### 4.3 SYS-03: Steering System

| Attribute | Specification |
|---|---|
| **ID** | SYS-03 |
| **Function** | Allow rider to control vehicle direction |
| **ASIL** | ASIL D (Steering failure = critical hazard) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **Handlebar Assembly** | SYS-03-C01 | Aluminum alloy, ergonomic grips, throttle + brake levers | Width: 440mm, adjustable height |
| **Steering Column** | SYS-03-C02 | Fork tube, headset bearings | ±45° max rotation, damped |
| **Steering Angle Sensor** | SYS-03-C03 | Rotary encoder / potentiometer | Resolution: 0.5°, Range: ±45° |
| **Folding Mechanism** | SYS-03-C04 | Quick-release latch for portability | Fold angle: 180°, locking detent |

#### Functional Breakdown

```
SYS-03: Steering System
├── F-STR-01: Direction Control
│   ├── Translate handlebar rotation to front wheel angle
│   ├── Provide tactile feedback (self-centering)
│   └── Ensure mechanical integrity at max speed
├── F-STR-02: Sensing
│   ├── Report steering angle to VCU (stability assist)
│   ├── Detect sharp turn (>30°) → limit speed
│   └── Detect folded state → disable drive
├── F-STR-03: Rider Input
│   ├── Throttle lever → analog signal (0-3.3V)
│   ├── Brake lever → analog signal + digital switch
│   └── Bell / Horn button → digital
└── F-STR-04: Safety
    ├── Mechanical lock in unfolded position
    ├── Fold sensor → VCU inhibit
    └── Redundant throttle signal validation
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-STR-01 | Steering Angle Sensor | VCU | ADC / ZeroMQ | Angle (degrees) | 20 Hz |
| IF-STR-02 | Throttle Lever | VCU | ADC / ZeroMQ | Throttle position (0-100%) | 50 Hz |
| IF-STR-03 | Brake Lever | VCU + Brake | ADC + Digital | Brake pressure (0-100%) + ON/OFF | 50 Hz |
| IF-STR-04 | Fold Sensor | VCU | Digital / ZeroMQ | Folded: True/False | Event |

---

### 4.4 SYS-04: Brake System

| Attribute | Specification |
|---|---|
| **ID** | SYS-04 |
| **Function** | Decelerate and stop the vehicle safely |
| **ASIL** | ASIL D (Brake failure = critical hazard) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **Front Disc Brake** | SYS-04-C01 | Mechanical disc brake, 120mm rotor | Max deceleration: 4 m/s², cable-actuated |
| **Rear Regen Brake** | SYS-04-C02 | Electronic braking via motor (VESC) | Max regen current: 15A, smooth ramp |
| **Brake Lever Sensors** | SYS-04-C03 | Left lever = Rear (regen), Right lever = Front (disc) | Analog position + digital ON/OFF |
| **Brake Light Controller** | SYS-04-C04 | LED strip at rear, activated on any braking | Brightness: 200 lumen, flash on hard brake |

#### Functional Breakdown

```
SYS-04: Brake System
├── F-BRK-01: Deceleration
│   ├── Front disc: Primary mechanical braking
│   ├── Rear regen: Primary electronic braking
│   ├── Blended braking: Regen first, disc supplements
│   └── Emergency stop: Full disc + max regen (<3m at 25km/h)
├── F-BRK-02: Regenerative Energy Recovery
│   ├── Convert kinetic energy during braking
│   ├── Return current to battery (max 15A)
│   ├── Disable regen when SOC > 95% or Temp > 55°C
│   └── Smooth torque transition (no jerk)
├── F-BRK-03: Brake Light
│   ├── Activate on any brake input
│   ├── Flash pattern for hard braking (decel > 3 m/s²)
│   └── Daytime running light (DRL) mode
└── F-BRK-04: Safety
    ├── Mechanical brake always available (no electronics needed)
    ├── Brake plausibility check (lever vs deceleration)
    ├── ABS simulation (pulse regen on low-grip surface)
    └── Parking brake (folded state locks wheel)
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-BRK-01 | Brake Levers | VCU | ADC / ZeroMQ | Left/Right brake position (0-100%) | 50 Hz |
| IF-BRK-02 | VCU | ESC | UART / ZeroMQ | Regen braking torque command | 50 Hz |
| IF-BRK-03 | VCU | Brake Light | GPIO / ZeroMQ | ON/OFF/FLASH | Event |
| IF-BRK-04 | Wheel Speed | VCU | Digital / ZeroMQ | Wheel lock detection | 100 Hz |

---

### 4.5 SYS-05: Tyre / Wheel System

| Attribute | Specification |
|---|---|
| **ID** | SYS-05 |
| **Function** | Provide traction, absorb micro-vibrations, enable speed measurement |
| **ASIL** | ASIL B (Tyre failure at speed = hazard) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **Front Tyre + Rim** | SYS-05-C01 | 10" × 2.5" pneumatic, tubeless | Pressure: 45-50 PSI, Load: 60kg max |
| **Rear Tyre + Rim** | SYS-05-C02 | 10" × 2.5" pneumatic, tubeless (hub motor integrated) | Pressure: 50-55 PSI, Load: 80kg max |
| **TPMS Sensors** | SYS-05-C03 | Valve-stem pressure + temp sensors (BLE) | Resolution: 0.1 PSI, Range: 0-80 PSI |
| **Wheel Speed Sensors** | SYS-05-C04 | Magnetic pickup + tone ring (front), Hall from motor (rear) | Resolution: 1 pulse/revolution |

#### Functional Breakdown

```
SYS-05: Tyre/Wheel System
├── F-TYR-01: Traction
│   ├── Maintain grip on dry/wet surfaces
│   ├── Puncture-resistant liner
│   └── Self-sealing tubeless compound
├── F-TYR-02: Speed Measurement
│   ├── Front wheel: Magnetic sensor pulse counting
│   ├── Rear wheel: Derived from motor ERPM
│   ├── Cross-validate front vs rear (slip detection)
│   └── Calculate odometer (cumulative distance)
├── F-TYR-03: Pressure Monitoring (TPMS)
│   ├── Report pressure to VCU via BLE
│   ├── Low pressure warning (<35 PSI)
│   ├── Critical pressure alert (<25 PSI → limit speed)
│   └── Temperature monitoring (unusual heat = friction issue)
└── F-TYR-04: Derived Calculations
    ├── Vehicle speed = avg(front_speed, rear_speed)
    ├── Slip ratio = (rear_speed - front_speed) / rear_speed
    ├── Range estimate = (remaining_Wh / Wh_per_km)
    └── Trip distance, avg speed, max speed
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-TYR-01 | Front Speed Sensor | VCU | Digital / ZeroMQ | Pulses per second | 100 Hz |
| IF-TYR-02 | Motor Hall (Rear) | ESC → VCU | UART / ZeroMQ | ERPM | 50 Hz |
| IF-TYR-03 | TPMS (BLE) | VCU | BLE / ZeroMQ | Pressure (PSI), Temp (°C) | 0.2 Hz |

---

### 4.6 SYS-06: Instrument Panel Cluster (IPC)

| Attribute | Specification |
|---|---|
| **ID** | SYS-06 |
| **Function** | Display vehicle status to rider, receive mode inputs |
| **ASIL** | QM (Quality Management — no safety impact) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **Display Unit** | SYS-06-C01 | 2.4" color LCD or OLED (simulated as Web UI) | Resolution: 320×240, Sunlight readable |
| **LED Indicators** | SYS-06-C02 | Power, BLE status, Fault, Headlight | 4× discrete LEDs |
| **Buzzer/Speaker** | SYS-06-C03 | Piezo buzzer for alerts | 85dB, multi-tone |
| **Ambient Light Sensor** | SYS-06-C04 | Photoresistor for auto-brightness | Range: 1-65000 lux |

#### Functional Breakdown

```
SYS-06: Instrument Panel Cluster (IPC)
├── F-IPC-01: Primary Display
│   ├── Current speed (large, center)
│   ├── Battery SOC (bar + percentage)
│   ├── Estimated range (km)
│   ├── Drive mode indicator (ECO/NORMAL/SPORT)
│   ├── Trip odometer
│   └── Clock
├── F-IPC-02: Warning & Alert System
│   ├── Battery low warning (SOC < 15%)
│   ├── Battery critical (SOC < 5%) → flashing
│   ├── Motor over-temperature
│   ├── Tyre pressure warning
│   ├── Brake fault indicator
│   ├── Connectivity lost
│   └── Fault code display (DTC-style)
├── F-IPC-03: Rider Interaction
│   ├── Mode button: ECO → NORMAL → SPORT → ECO
│   ├── Power ON/OFF (long press)
│   ├── Trip reset (double tap)
│   └── Headlight toggle
├── F-IPC-04: Lighting Control
│   ├── Headlight (auto ON at low ambient light)
│   ├── Tail light (always ON when powered)
│   ├── Brake light (triggered by brake system)
│   └── Turn signals (future: handlebar buttons)
└── F-IPC-05: Audible Alerts
    ├── Startup chime
    ├── Low battery beep (every 30s)
    ├── Critical fault continuous tone
    └── Speed limit reached (single beep)
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-IPC-01 | VCU | IPC | WebSocket / ZeroMQ | All vehicle telemetry (JSON) | 10 Hz |
| IF-IPC-02 | IPC | VCU | WebSocket / ZeroMQ | Mode change, Power button | Event |
| IF-IPC-03 | Ambient Sensor | IPC | ADC | Light level (lux) | 1 Hz |

---

### 4.7 SYS-07: Suspension System

| Attribute | Specification |
|---|---|
| **ID** | SYS-07 |
| **Function** | Absorb road irregularities, maintain tyre contact, provide rider comfort |
| **ASIL** | ASIL A (Suspension failure = reduced stability) |

#### Components

| Component | ID | Description | Key Parameters |
|---|---|---|---|
| **Front Fork** | SYS-07-C01 | Telescopic spring fork | Travel: 30mm, Spring rate: 20 N/mm |
| **Rear Suspension** | SYS-07-C02 | Single-arm spring/damper | Travel: 25mm, Adjustable preload |
| **Ride Height Sensor** | SYS-07-C03 | Linear potentiometer (optional) | Resolution: 1mm |

#### Functional Breakdown

```
SYS-07: Suspension System
├── F-SUS-01: Vibration Isolation
│   ├── Absorb bumps up to 30mm (front) / 25mm (rear)
│   ├── Maintain tyre-road contact
│   └── Damping: prevent oscillation (< 2 cycles to settle)
├── F-SUS-02: Load Management
│   ├── Support rider weight (up to 100kg)
│   ├── Preload adjustment for rider weight
│   └── Progressive spring rate for heavy loads
├── F-SUS-03: Sensing (Optional / Advanced)
│   ├── Report ride height to VCU
│   ├── Detect rough road surface (accelerometer-based)
│   ├── Adjust motor response for terrain
│   └── Log road quality data for city planning (IoT use case)
└── F-SUS-04: Safety
    ├── Bottom-out bumper (prevent metal-to-metal contact)
    ├── Fork lockout for folded transport
    └── Visual inspection indicators (wear marks)
```

#### Interfaces

| Interface | From | To | Protocol | Data | Rate |
|---|---|---|---|---|---|
| IF-SUS-01 | Ride Height Sensor | VCU | ADC / ZeroMQ | Displacement (mm) | 10 Hz |
| IF-SUS-02 | Accelerometer (VCU) | VCU | Internal | Vibration amplitude (g) | 100 Hz |

---

## 5. E/E Architecture — Signal Flow

```mermaid
graph LR
    subgraph Sensors["Sensor Layer"]
        THR["Throttle"]
        BRK_L["Brake Levers"]
        HALL["Hall Sensors"]
        TPMS["TPMS"]
        STEER["Steering Angle"]
        FOLD["Fold Sensor"]
        TEMP_B["Battery Temp"]
        TEMP_M["Motor Temp"]
        SPEED["Wheel Speed"]
        AMB["Ambient Light"]
        ACCEL["Accelerometer"]
    end

    subgraph Processing["Processing Layer"]
        VCU_MAIN["VCU Main SoC<br/>(Ubuntu Core)"]
        VCU_SAFE["Safety MCU<br/>(Co-Processor)"]
        ESC["ESC / VESC<br/>(Motor Controller)"]
        BMS_IC["BMS IC<br/>(Cell Monitor)"]
    end

    subgraph Actuators["Actuator Layer"]
        MOTOR["BLDC Motor"]
        LIGHT_H["Headlight"]
        LIGHT_T["Tail/Brake Light"]
        BUZZER["Buzzer"]
        DISPLAY["IPC Display"]
        BLE["BLE Module"]
    end

    THR --> VCU_MAIN
    BRK_L --> VCU_MAIN
    STEER --> VCU_MAIN
    FOLD --> VCU_SAFE
    SPEED --> VCU_MAIN
    TPMS -->|BLE| VCU_MAIN
    AMB --> VCU_MAIN
    ACCEL --> VCU_MAIN

    TEMP_B --> BMS_IC
    BMS_IC -->|UART| VCU_MAIN

    HALL --> ESC
    TEMP_M --> ESC
    VCU_MAIN -->|UART| ESC
    ESC --> MOTOR

    VCU_MAIN --> DISPLAY
    VCU_MAIN --> LIGHT_H
    VCU_MAIN --> LIGHT_T
    VCU_MAIN --> BUZZER
    VCU_MAIN --> BLE

    VCU_SAFE -->|Watchdog| VCU_MAIN
    VCU_SAFE -->|HW Kill| ESC
```

---

## 6. Software Architecture Mapping

Each subsystem maps to a **software service** running on Ubuntu:

| Subsystem | Software Service | Process Name | Systemd Unit |
|---|---|---|---|
| SYS-01: Battery | `bms_service.py` | `sdes-bms` | `sdes-bms.service` |
| SYS-02: Motor | `motor_service.py` | `sdes-motor` | `sdes-motor.service` |
| SYS-03: Steering | `steering_service.py` | `sdes-steering` | `sdes-steering.service` |
| SYS-04: Brake | `brake_service.py` | `sdes-brake` | `sdes-brake.service` |
| SYS-05: Tyre/Wheel | `tyre_service.py` | `sdes-tyre` | `sdes-tyre.service` |
| SYS-06: IPC | `ipc_service.py` | `sdes-ipc` | `sdes-ipc.service` |
| SYS-07: Suspension | `suspension_service.py` | `sdes-suspension` | `sdes-suspension.service` |
| SYS-08: VCU | `vcu_service.py` | `sdes-vcu` | `sdes-vcu.service` |
| SYS-09: Connectivity | `connectivity_service.py` | `sdes-conn` | `sdes-conn.service` |

**Message Bus:** All services communicate via **ZeroMQ PUB/SUB** on `tcp://localhost:5555`

**Topics:**
- `battery/status` — SOC, voltage, current, temp, faults
- `motor/telemetry` — RPM, current, temp, mode
- `motor/command` — Torque request, speed limit
- `steering/input` — Throttle %, brake %, angle, fold state
- `brake/command` — Regen torque, brake light
- `tyre/status` — Speed, pressure, slip ratio
- `suspension/status` — Ride height, vibration level
- `vehicle/state` — Overall state machine (INIT/READY/DRIVE/FAULT/SHUTDOWN)
- `ipc/display` — Aggregated data for dashboard
- `ipc/input` — Mode button, power button
- `safety/alert` — Faults, warnings, DTC codes

---

## 7. Vehicle State Machine

```mermaid
stateDiagram-v2
    [*] --> OFF
    OFF --> INIT: Power Button Pressed
    INIT --> SELF_TEST: Boot Complete
    SELF_TEST --> READY: All Systems OK
    SELF_TEST --> FAULT: System Check Failed
    READY --> DRIVE: Throttle > 0 AND Brake = 0
    DRIVE --> BRAKING: Brake > 0
    BRAKING --> DRIVE: Brake Released AND Throttle > 0
    BRAKING --> READY: Speed = 0
    DRIVE --> READY: Throttle = 0 AND Speed = 0
    DRIVE --> REGEN: Throttle = 0 AND Speed > 0
    REGEN --> READY: Speed = 0
    REGEN --> DRIVE: Throttle > 0

    READY --> FAULT: Any Critical Alert
    DRIVE --> FAULT: Any Critical Alert
    BRAKING --> FAULT: Any Critical Alert
    REGEN --> FAULT: Any Critical Alert

    FAULT --> SAFE_STOP: Motor Shutdown
    SAFE_STOP --> OFF: System Power Down
    FAULT --> READY: Fault Cleared (non-critical)

    READY --> OFF: Power Button (Long Press)
    OFF --> [*]
```

---

## 8. Next Steps

| Step | Document | Description |
|---|---|---|
| **→ NEXT** | `02_Requirements_Specification.yaml` | Formal requirements for each subsystem |
| Step 3 | `03_EE_Architecture.md` | Detailed wiring + network topology |
| Step 4 | `04_Software_Architecture.md` | Service design, API contracts, data models |
| Step 5 | `05_Safety_Analysis.md` | Hazard analysis (HARA), ASIL allocation |
| Step 6 | Code Implementation | Phase-by-phase build |

---

> **Architect's Note:** This decomposition follows the pattern used at OEMs like BMW, Mercedes, and Tesla — starting from vehicle-level functions, decomposing into subsystems, then components, then interfaces. The key difference in our SDV approach: every subsystem is a **software service** on a shared compute platform, not a dedicated ECU. 
