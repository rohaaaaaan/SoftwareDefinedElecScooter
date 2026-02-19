# 📐 SDES — SysML Diagrams

| Document ID | SDES-SML-001 |
|---|---|
| Version | 1.0 |
| Author | Rohan (Solutions Architect) |
| Date | 2026-02-16 |
| Status | DRAFT |
| Traceability | SDES-SDD-001 (Systems Decomposition), SDES-REQ-001 (Requirements) |

> **Note:** These diagrams follow SysML conventions rendered using Mermaid.
> SysML diagram types covered:
> 1. **Block Definition Diagram (BDD)** — System structure
> 2. **Internal Block Diagram (IBD)** — Internal connections
> 3. **Requirements Diagram** — Requirement traceability
> 4. **Use Case Diagram** — Actor interactions
> 5. **Activity Diagram** — Process flows
> 6. **Sequence Diagram** — Runtime interactions
> 7. **State Machine Diagram** — Vehicle states

---

## 1. Block Definition Diagram (BDD) — Vehicle System Structure

The BDD defines the hierarchical decomposition of the SDES into blocks (subsystems) and their relationships.

### 1.1 Top-Level BDD

```mermaid
classDiagram
    class SDES_Vehicle {
        <<block>>
        +maxSpeed : km/h = 25
        +range : km = 30
        +weight : kg = 15
        +ipRating : string = "IPX5"
        +powerOn()
        +selfTest()
        +shutdown()
    }

    class BatterySystem {
        <<block>>
        +nominalVoltage : V = 36
        +capacity : Ah = 10.5
        +config : string = "10S3P"
        +cellType : string = "Samsung 35E"
        +getSOC() float
        +getVoltage() float
        +getCurrent() float
        +getTemperature() float
        +isHealthy() bool
    }

    class MotorSystem {
        <<block>>
        +ratedPower : W = 350
        +peakPower : W = 700
        +motorType : string = "BLDC Hub"
        +controlMethod : string = "FOC"
        +setTorque(Nm)
        +setSpeedLimit(km/h)
        +getRPM() int
        +getTemp() float
        +enableRegen(current_A)
    }

    class SteeringSystem {
        <<block>>
        +maxAngle : deg = 45
        +hasFolding : bool = true
        +getThrottlePosition() float
        +getSteeringAngle() float
        +getBrakePosition() float
        +isFolded() bool
    }

    class BrakeSystem {
        <<block>>
        +frontType : string = "Disc 120mm"
        +rearType : string = "Regenerative"
        +maxRegen : A = 15
        +applyRegen(torque)
        +activateBrakeLight()
        +getDeceleration() float
    }

    class TyreWheelSystem {
        <<block>>
        +tyreSize : string = "10x2.5 inch"
        +tyreType : string = "Pneumatic Tubeless"
        +getSpeed() float
        +getPressure() float
        +getSlipRatio() float
        +getOdometer() float
    }

    class IPC {
        <<block>>
        +displaySize : string = "2.4 inch"
        +displayType : string = "Web UI"
        +updateDisplay(data)
        +showWarning(code)
        +playBuzzer(pattern)
        +setDriveMode(mode)
    }

    class SuspensionSystem {
        <<block>>
        +frontTravel : mm = 30
        +rearTravel : mm = 25
        +frontType : string = "Telescopic Spring"
        +getRideHeight() float
        +getVibrationLevel() float
    }

    class VCU {
        <<block>>
        +mainSoC : string = "RPi/iMX"
        +safetyMCU : string = "Co-Processor"
        +state : VehicleState
        +processThrottle()
        +processBrake()
        +checkSafety()
        +publishState()
    }

    class ConnectivityModule {
        <<block>>
        +ble : bool = true
        +wifi : bool = true
        +gps : bool = true
        +sendTelemetry()
        +receiveOTA()
        +pairPhone()
    }

    SDES_Vehicle *-- BatterySystem : contains
    SDES_Vehicle *-- MotorSystem : contains
    SDES_Vehicle *-- SteeringSystem : contains
    SDES_Vehicle *-- BrakeSystem : contains
    SDES_Vehicle *-- TyreWheelSystem : contains
    SDES_Vehicle *-- IPC : contains
    SDES_Vehicle *-- SuspensionSystem : contains
    SDES_Vehicle *-- VCU : contains
    SDES_Vehicle *-- ConnectivityModule : contains

    VCU --> BatterySystem : monitors
    VCU --> MotorSystem : commands
    VCU --> SteeringSystem : reads
    VCU --> BrakeSystem : commands
    VCU --> TyreWheelSystem : reads
    VCU --> IPC : updates
    VCU --> SuspensionSystem : reads
    VCU --> ConnectivityModule : uses
    BatterySystem --> MotorSystem : powers
    BrakeSystem --> MotorSystem : regen command
```

### 1.2 Battery System Internal BDD

```mermaid
classDiagram
    class BatterySystem {
        <<block>>
    }

    class BatteryPack {
        <<block>>
        +cells : int = 30
        +series : int = 10
        +parallel : int = 3
        +nomVoltage : V = 36
        +maxVoltage : V = 42
        +minVoltage : V = 30
        +energyCapacity : Wh = 378
    }

    class BMS_Controller {
        <<block>>
        +socAlgorithm : string = "Coulomb Counting"
        +balancingMethod : string = "Passive"
        +measureCellVoltages()
        +estimateSOC()
        +balanceCells()
        +detectFaults()
        +controlContactor()
    }

    class ThermalManagement {
        <<block>>
        +sensorCount : int = 4
        +coolingType : string = "Passive"
        +maxTemp : C = 60
        +readTemperatures()
        +checkThermalLimits()
    }

    class ChargePortInterface {
        <<block>>
        +connectorType : string = "DC Barrel"
        +chargerVoltage : V = 42
        +chargerCurrent : A = 2
        +detectCharger()
        +controlCharging()
    }

    BatterySystem *-- BatteryPack
    BatterySystem *-- BMS_Controller
    BatterySystem *-- ThermalManagement
    BatterySystem *-- ChargePortInterface

    BMS_Controller --> BatteryPack : monitors cells
    BMS_Controller --> ThermalManagement : reads temp
    BMS_Controller --> ChargePortInterface : controls charge
```

---

## 2. Internal Block Diagram (IBD) — Signal Flow

The IBD shows the internal connections and data flow between subsystem ports.

### 2.1 VCU Internal Block Diagram

```mermaid
graph TB
    subgraph VCU_IBD["VCU Internal Block Diagram"]
        direction TB

        subgraph Inputs["Input Ports"]
            p_throttle["p_throttle<br/>float 0-100%<br/>50 Hz"]
            p_brake["p_brake<br/>float 0-100%<br/>50 Hz"]
            p_steer_angle["p_steerAngle<br/>float ±45°<br/>20 Hz"]
            p_fold["p_foldState<br/>bool<br/>Event"]
            p_bat_status["p_batStatus<br/>SOC,V,I,T<br/>10 Hz"]
            p_mot_telem["p_motTelemetry<br/>RPM,I,T<br/>50 Hz"]
            p_wheel_speed["p_wheelSpeed<br/>km/h<br/>50 Hz"]
            p_tpms["p_tyrePressure<br/>PSI<br/>0.2 Hz"]
            p_ride_height["p_rideHeight<br/>mm<br/>10 Hz"]
            p_mode_btn["p_modeButton<br/>Event"]
        end

        subgraph Processing["Processing Blocks"]
            INPUT_VALID["Input<br/>Validator"]
            STATE_MACHINE["Vehicle State<br/>Machine"]
            TORQUE_CALC["Torque<br/>Calculator"]
            SAFETY_MGR["Safety<br/>Manager"]
            RANGE_EST["Range<br/>Estimator"]
            DTC_MGR["DTC<br/>Manager"]
        end

        subgraph Outputs["Output Ports"]
            p_mot_cmd["p_motorCommand<br/>Torque, SpeedLim<br/>50 Hz"]
            p_regen_cmd["p_regenCommand<br/>RegenTorque<br/>50 Hz"]
            p_ipc_data["p_ipcData<br/>JSON blob<br/>10 Hz"]
            p_brake_light["p_brakeLight<br/>ON/OFF/FLASH<br/>Event"]
            p_vehicle_state["p_vehicleState<br/>StateEnum<br/>Event"]
            p_safety_alert["p_safetyAlert<br/>DTC code<br/>Event"]
        end

        p_throttle --> INPUT_VALID
        p_brake --> INPUT_VALID
        p_steer_angle --> INPUT_VALID
        p_fold --> SAFETY_MGR

        INPUT_VALID --> STATE_MACHINE
        INPUT_VALID --> TORQUE_CALC
        p_bat_status --> SAFETY_MGR
        p_bat_status --> RANGE_EST
        p_mot_telem --> SAFETY_MGR
        p_wheel_speed --> TORQUE_CALC
        p_tpms --> SAFETY_MGR
        p_mode_btn --> STATE_MACHINE

        STATE_MACHINE --> TORQUE_CALC
        SAFETY_MGR --> STATE_MACHINE
        SAFETY_MGR --> DTC_MGR

        TORQUE_CALC --> p_mot_cmd
        TORQUE_CALC --> p_regen_cmd
        STATE_MACHINE --> p_vehicle_state
        DTC_MGR --> p_safety_alert
        RANGE_EST --> p_ipc_data
        STATE_MACHINE --> p_ipc_data
        INPUT_VALID --> p_brake_light
    end
```

---

## 3. Requirements Diagram — Traceability

### 3.1 Vehicle-Level Requirements Traceability

```mermaid
graph TD
    subgraph Vehicle_Reqs["Vehicle-Level Requirements"]
        R_VEH001["REQ-VEH-001<br/>Max Speed 25 km/h<br/>ASIL C"]
        R_VEH002["REQ-VEH-002<br/>Range 30 km<br/>QM"]
        R_VEH003["REQ-VEH-003<br/>Stop in 3m from 25km/h<br/>ASIL D"]
        R_VEH006["REQ-VEH-006<br/>Vehicle State Machine<br/>ASIL C"]
        R_VEH007["REQ-VEH-007<br/>Startup Self-Test<br/>ASIL C"]
    end

    subgraph Derived_Battery["Derived: Battery"]
        R_BAT001["REQ-BAT-001<br/>Voltage 30-42V"]
        R_BAT004["REQ-BAT-004<br/>Over-V Protect"]
        R_BAT005["REQ-BAT-005<br/>Under-V Protect"]
        R_BAT006["REQ-BAT-006<br/>Over-Temp 60°C"]
    end

    subgraph Derived_Motor["Derived: Motor"]
        R_MOT005["REQ-MOT-005<br/>Speed Modes"]
        R_MOT009["REQ-MOT-009<br/>Stuck Throttle"]
        R_MOT006["REQ-MOT-006<br/>Regen Braking"]
        R_MOT003["REQ-MOT-003<br/>50ms Response"]
    end

    subgraph Derived_Brake["Derived: Brake"]
        R_BRK001["REQ-BRK-001<br/>Stop Distance 3m"]
        R_BRK002["REQ-BRK-002<br/>Mech Brake Indep."]
        R_BRK003["REQ-BRK-003<br/>Blended Braking"]
    end

    subgraph Derived_Steering["Derived: Steering"]
        R_STR002["REQ-STR-002<br/>Throttle Validation"]
        R_STR005["REQ-STR-005<br/>Fold Detection"]
    end

    R_VEH001 -->|deriveReqt| R_MOT005
    R_VEH001 -->|deriveReqt| R_MOT003
    R_VEH002 -->|deriveReqt| R_BAT001
    R_VEH003 -->|deriveReqt| R_BRK001
    R_VEH003 -->|deriveReqt| R_BRK002
    R_VEH003 -->|deriveReqt| R_BRK003
    R_VEH003 -->|deriveReqt| R_MOT006
    R_VEH006 -->|deriveReqt| R_MOT009
    R_VEH006 -->|deriveReqt| R_STR005
    R_VEH007 -->|deriveReqt| R_BAT004
    R_VEH007 -->|deriveReqt| R_BAT005
    R_VEH007 -->|deriveReqt| R_BAT006
    R_VEH007 -->|deriveReqt| R_STR002

    style R_VEH003 fill:#ff6b6b,color:#fff
    style R_BRK001 fill:#ff6b6b,color:#fff
    style R_BRK002 fill:#ff6b6b,color:#fff
    style R_STR002 fill:#ff6b6b,color:#fff
    style R_STR005 fill:#ff6b6b,color:#fff
    style R_MOT009 fill:#ff6b6b,color:#fff
```

> **Legend:** 🔴 Red = ASIL D (Highest Safety), arrows = `«deriveReqt»` stereotype

### 3.2 Safety Requirements Traceability Matrix

| Req ID | Requirement | ASIL | Satisfies | Verified By | Test ID |
|---|---|---|---|---|---|
| REQ-VEH-003 | Stop in 3m | ASIL D | — (Top level) | TEST | TST-VEH-003 |
| REQ-BRK-001 | Combined stopping distance | ASIL D | REQ-VEH-003 | TEST | TST-BRK-001 |
| REQ-BRK-002 | Mech brake independence | ASIL D | REQ-VEH-003 | ANALYSIS | TST-BRK-002 |
| REQ-STR-002 | Throttle validation | ASIL D | REQ-VEH-006 | TEST | TST-STR-002 |
| REQ-STR-005 | Fold state blocks drive | ASIL D | REQ-VEH-006 | TEST | TST-STR-005 |
| REQ-MOT-009 | Stuck throttle detection | ASIL D | REQ-VEH-006 | TEST | TST-MOT-009 |
| REQ-VEH-001 | Max speed | ASIL C | — (Regulatory) | TEST | TST-VEH-001 |
| REQ-VEH-006 | State machine | ASIL C | — (Top level) | TEST | TST-VEH-006 |
| REQ-VEH-007 | Self-test | ASIL C | — (Top level) | TEST | TST-VEH-007 |
| REQ-MOT-003 | 50ms torque response | ASIL C | REQ-VEH-001 | TEST | TST-MOT-003 |
| REQ-MOT-004 | Smooth startup <0.5g | ASIL C | REQ-VEH-006 | TEST | TST-MOT-004 |
| REQ-MOT-005 | Speed modes | ASIL C | REQ-VEH-001 | TEST | TST-MOT-005 |
| REQ-MOT-006 | Regen braking | ASIL C | REQ-VEH-003 | TEST | TST-MOT-006 |
| REQ-BRK-003 | Blended braking | ASIL C | REQ-VEH-003 | TEST | TST-BRK-003 |
| REQ-VCU-001 | Watchdog | ASIL C | REQ-VEH-007 | TEST | TST-VCU-001 |
| REQ-VCU-002 | Service health | ASIL C | REQ-VEH-007 | TEST | TST-VCU-002 |

---

## 4. Use Case Diagram

```mermaid
graph TB
    subgraph Actors
        RIDER["🧑 Rider"]
        MECHANIC["🔧 Mechanic"]
        CLOUD_SRV["☁️ Cloud Server"]
        PHONE_APP["📱 Phone App"]
    end

    subgraph SDES_UseCases["SDES Use Cases"]
        UC01["UC-01: Power On/Off"]
        UC02["UC-02: Ride Scooter"]
        UC03["UC-03: Brake"]
        UC04["UC-04: Change Drive Mode"]
        UC05["UC-05: View Dashboard"]
        UC06["UC-06: Charge Battery"]
        UC07["UC-07: Fold/Unfold"]
        UC08["UC-08: Check Tyre Pressure"]
        UC09["UC-09: Receive OTA Update"]
        UC10["UC-10: View Trip History"]
        UC11["UC-11: Read Fault Codes"]
        UC12["UC-12: Lock/Unlock via App"]
        UC13["UC-13: Emergency Stop"]
        UC14["UC-14: Find Scooter via GPS"]
    end

    RIDER --> UC01
    RIDER --> UC02
    RIDER --> UC03
    RIDER --> UC04
    RIDER --> UC05
    RIDER --> UC06
    RIDER --> UC07
    RIDER --> UC08
    RIDER --> UC13

    MECHANIC --> UC11
    MECHANIC --> UC08

    CLOUD_SRV --> UC09
    CLOUD_SRV --> UC14

    PHONE_APP --> UC10
    PHONE_APP --> UC12
    PHONE_APP --> UC14
    PHONE_APP --> UC11

    UC02 -.->|includes| UC05
    UC03 -.->|includes| UC02
    UC13 -.->|extends| UC03
```

---

## 5. Activity Diagrams

### 5.1 Ride Scooter — Main Activity Flow

```mermaid
flowchart TD
    START(("●")) --> A1["Rider presses<br/>Power Button"]
    A1 --> A2["VCU initializes<br/>all services"]
    A2 --> A3{"Self-Test<br/>Passed?"}
    A3 -->|No| A4["Display Fault<br/>Code on IPC"]
    A4 --> A5["Enter FAULT state"]
    A5 --> END1(("◉"))

    A3 -->|Yes| A6["Enter READY state<br/>Display dash"]
    A6 --> A7{"Scooter<br/>Folded?"}
    A7 -->|Yes| A8["Display: UNFOLD<br/>TO RIDE"]
    A8 --> A7

    A7 -->|No| A9{"Throttle<br/>Input?"}
    A9 -->|No| A10{"Power Button<br/>Long Press?"}
    A10 -->|Yes| A11["Shutdown"]
    A11 --> END2(("◉"))
    A10 -->|No| A9

    A9 -->|Yes| A12{"Throttle was<br/>0 at boot?"}
    A12 -->|No, Stuck!| A13["FAULT:<br/>Stuck Throttle<br/>DTC-MOT-001"]
    A13 --> END3(("◉"))

    A12 -->|Yes, Valid| A14["Enter DRIVE state"]
    A14 --> A15["VCU calculates<br/>torque demand"]
    A15 --> A16["ESC commands<br/>motor"]
    A16 --> A17{"Brake<br/>Input?"}
    A17 -->|Yes| A18["Apply regen +<br/>activate brake light"]
    A18 --> A19{"Speed<br/>= 0?"}
    A19 -->|Yes| A6
    A19 -->|No| A17

    A17 -->|No| A20{"Throttle<br/>= 0?"}
    A20 -->|Yes, Coast| A21["Enter REGEN<br/>(coast-down regen)"]
    A21 --> A19
    A20 -->|No| A22{"Safety<br/>Alert?"}
    A22 -->|Yes| A23["Enter FAULT<br/>→ SAFE_STOP"]
    A23 --> END4(("◉"))
    A22 -->|No| A15
```

### 5.2 Battery Charging Activity

```mermaid
flowchart TD
    START(("●")) --> C1["Charger plugged in"]
    C1 --> C2{"Vehicle in<br/>READY or OFF?"}
    C2 -->|No, DRIVING| C3["Ignore charger<br/>(safety)"]
    C3 --> END1(("◉"))

    C2 -->|Yes| C4["BMS detects<br/>charger voltage"]
    C4 --> C5{"Cell voltage<br/>< 2.5V?"}
    C5 -->|Yes| C6["Pre-charge<br/>trickle mode<br/>(100mA)"]
    C6 --> C7{"Cell voltage<br/>> 3.0V?"}
    C7 -->|No| C6
    C7 -->|Yes| C8

    C5 -->|No| C8["Constant Current<br/>(CC) Phase<br/>2A"]
    C8 --> C9{"Any cell<br/>> 4.20V?"}
    C9 -->|No| C10["Continue CC"]
    C10 --> C9

    C9 -->|Yes| C11["Constant Voltage<br/>(CV) Phase<br/>42V fixed"]
    C11 --> C12{"Current<br/>< 100mA?"}
    C12 -->|No| C13["Continue CV +<br/>Balance cells"]
    C13 --> C12

    C12 -->|Yes| C14["Charge Complete<br/>SOC = 100%"]
    C14 --> C15["IPC: Full Charge ✓<br/>Buzzer: 3 beeps"]
    C15 --> END2(("◉"))
```

---

## 6. Sequence Diagrams

### 6.1 Normal Drive Sequence (Single Cycle)

```mermaid
sequenceDiagram
    participant R as Rider
    participant STR as Steering<br/>(Throttle)
    participant VCU as VCU
    participant SM as Safety<br/>Manager
    participant BMS as BMS
    participant ESC as ESC/VESC
    participant MOT as Motor
    participant IPC as IPC Display
    participant TYR as Tyre/Wheel

    R->>STR: Apply throttle (60%)

    rect rgb(230, 245, 255)
    Note over STR,VCU: Input Processing (every 20ms)
    STR->>VCU: throttle_position: 60%
    STR->>VCU: brake_position: 0%
    STR->>VCU: steering_angle: 2°
    end

    rect rgb(255, 245, 230)
    Note over VCU,SM: Safety Checks
    VCU->>SM: check_safety(throttle=60%, state=DRIVE)
    BMS->>SM: battery_status(SOC=72%, V=38.4, T=32°C)
    TYR->>SM: tyre_pressure(F=48, R=52 PSI)
    SM->>VCU: SAFE ✓
    end

    rect rgb(230, 255, 230)
    Note over VCU,MOT: Motor Control
    VCU->>VCU: calc_torque(throttle=60%, mode=NORMAL, speed=18km/h)
    VCU->>ESC: torque_request(8.5 Nm)
    ESC->>MOT: Phase current (12A FOC)
    MOT-->>ESC: RPM=420, Temp=45°C
    ESC-->>VCU: motor_telemetry(RPM=420, I=12A, T=45°C)
    end

    rect rgb(245, 230, 255)
    Note over VCU,IPC: Display Update
    TYR-->>VCU: wheel_speed(19.2 km/h)
    VCU->>IPC: display_update(speed=19, SOC=72%, range=28km, mode=NORMAL)
    IPC->>R: 📊 Dashboard shows 19 km/h
    end
```

### 6.2 Emergency Brake Sequence

```mermaid
sequenceDiagram
    participant R as Rider
    participant STR as Steering<br/>(Brake Lever)
    participant VCU as VCU
    participant ESC as ESC/VESC
    participant MOT as Motor
    participant BMS as BMS
    participant BRK as Brake Light
    participant IPC as IPC Display
    participant TYR as Tyre/Wheel

    Note over R: Obstacle detected!
    R->>STR: Pull both brake levers (100%)

    rect rgb(255, 230, 230)
    Note over STR,VCU: Brake Input (< 20ms)
    STR->>VCU: brake_left: 100% (rear/regen)
    STR->>VCU: brake_right: 100% (front/disc)
    STR->>VCU: brake_digital: ON
    end

    VCU->>VCU: state = BRAKING
    VCU->>BRK: FLASH (hard brake pattern)

    rect rgb(255, 245, 230)
    Note over VCU,MOT: Blended Braking
    VCU->>VCU: calc_regen(brake=100%, speed=25km/h)
    BMS-->>VCU: SOC=45% (regen OK)
    VCU->>ESC: regen_brake(current=15A)
    ESC->>MOT: Reverse torque applied
    Note over R: Front disc: Rider cable force
    end

    loop Deceleration Loop (every 20ms)
        TYR-->>VCU: speed decreasing...
        TYR-->>VCU: front_speed vs rear_speed
        VCU->>VCU: check_wheel_lock(slip_ratio)

        alt Wheel Lock Detected (slip > 15%)
            VCU->>ESC: reduce_regen(50%)
            Note over VCU: ABS-like pulse
        end
    end

    TYR-->>VCU: speed = 0 km/h
    VCU->>VCU: state = READY
    VCU->>ESC: torque_request(0)
    VCU->>BRK: OFF
    VCU->>IPC: "Stopped. Ready."
    IPC->>R: 📊 Speed: 0 | Status: READY
```

### 6.3 Fault Detection Sequence (Battery Over-Temperature)

```mermaid
sequenceDiagram
    participant BMS as BMS Service
    participant ZMQ as Message Bus<br/>(ZeroMQ)
    participant SM as Safety Manager
    participant VCU as VCU
    participant ESC as ESC/VESC
    participant IPC as IPC Display
    participant LOG as Telemetry Logger

    Note over BMS: Temp sensor reads 62°C!

    BMS->>BMS: checkThermalLimits()
    BMS->>ZMQ: PUB battery/status<br/>{temp: 62, fault: "OVER_TEMP"}

    ZMQ->>SM: SUB battery/status
    ZMQ->>LOG: SUB battery/status
    ZMQ->>IPC: SUB battery/status

    SM->>SM: evaluateFault("BAT_OVER_TEMP", ASIL_B)
    SM->>ZMQ: PUB safety/alert<br/>{code: "DTC-BAT-003",<br/>severity: "CRITICAL",<br/>action: "SAFE_STOP"}

    ZMQ->>VCU: SUB safety/alert
    VCU->>VCU: state = FAULT

    rect rgb(255, 200, 200)
    Note over VCU,ESC: SAFE STOP Procedure
    VCU->>ESC: torque_request(0)
    VCU->>ESC: disable_motor()
    ESC->>ESC: Motor OFF ✓
    end

    VCU->>ZMQ: PUB vehicle/state {state: "SAFE_STOP"}
    ZMQ->>IPC: SUB vehicle/state

    IPC->>IPC: showWarning("🔴 BATTERY OVERTEMP<br/>DTC-BAT-003<br/>Motor Disabled")

    LOG->>LOG: log("DTC-BAT-003",<br/>timestamp, all_data)

    BMS->>BMS: openContactor()
    Note over BMS: Battery disconnected
```

---

## 7. State Machine Diagram (Detailed)

```mermaid
stateDiagram-v2
    [*] --> OFF

    state OFF {
        [*] --> Dormant
        Dormant: All systems powered down
        Dormant: BLE beacon active (find my scooter)
        Dormant: Charger detection active
    }

    OFF --> INIT: Power Button Pressed

    state INIT {
        [*] --> BootOS
        BootOS: Ubuntu Core booting
        BootOS --> StartServices: Systemd starts services
        StartServices: BMS → Motor → Steering → Brake → Tyre → IPC
        StartServices --> ServiceReady: All services report healthy
    }

    INIT --> SELF_TEST: All Services Started

    state SELF_TEST {
        [*] --> CheckBattery
        CheckBattery: SOC > 5%? Voltage in range? Temp < 55°C?
        CheckBattery --> CheckMotor: Battery OK
        CheckMotor: ESC responds? Hall sensors valid?
        CheckMotor --> CheckSteering: Motor OK
        CheckSteering: Throttle at 0? Fold sensor valid?
        CheckSteering --> CheckBrakes: Steering OK
        CheckBrakes: Brake levers at 0? No stuck levers?
        CheckBrakes --> CheckTyres: Brakes OK
        CheckTyres: Pressure > 25 PSI?
        CheckTyres --> AllPassed: Tyres OK
    }

    SELF_TEST --> READY: All Checks Passed ✓
    SELF_TEST --> FAULT: Any Check Failed ✗

    state READY {
        [*] --> Standby
        Standby: IPC showing dashboard
        Standby: Waiting for throttle input
        Standby: Motor disabled
        Standby: Auto-sleep timer running (5 min)
    }

    READY --> DRIVE: Throttle > 0 AND Brake = 0 AND NOT Folded
    READY --> OFF: Power Button Long Press OR Auto-Sleep

    state DRIVE {
        [*] --> Accelerating
        Accelerating: Torque applied per throttle
        Accelerating --> CruisePower: Speed near target
        CruisePower: Maintaining speed, lower current
        CruisePower --> Accelerating: Throttle increased
    }

    DRIVE --> BRAKING: Any Brake Lever > 10%
    DRIVE --> REGEN: Throttle = 0 AND Speed > 3 km/h
    DRIVE --> READY: Speed = 0 AND Throttle = 0
    DRIVE --> FAULT: Safety Alert Triggered

    state BRAKING {
        [*] --> ApplyRegen
        ApplyRegen: Regen current proportional to lever
        ApplyRegen --> BlendedBraking: Decel demand > regen capacity
        BlendedBraking: Front disc supplements regen
    }

    BRAKING --> DRIVE: Brake Released AND Throttle > 0
    BRAKING --> READY: Speed = 0
    BRAKING --> FAULT: Safety Alert Triggered

    state REGEN {
        [*] --> CoastDown
        CoastDown: Light regen applied
        CoastDown: Energy recovery active
    }

    REGEN --> DRIVE: Throttle > 0
    REGEN --> READY: Speed < 3 km/h
    REGEN --> BRAKING: Brake Lever > 10%
    REGEN --> FAULT: Safety Alert Triggered

    state FAULT {
        [*] --> EvaluateSeverity
        EvaluateSeverity --> NonCritical: Warning only
        EvaluateSeverity --> Critical: Motor must stop
        NonCritical: Display warning, allow limited operation
        Critical --> SafeStop: Execute safe stop procedure
    }

    FAULT --> READY: Non-critical fault cleared
    FAULT --> SAFE_STOP: Critical fault

    state SAFE_STOP {
        [*] --> MotorOff
        MotorOff: Torque = 0, motor disabled
        MotorOff --> LogFault: Record DTC
        LogFault --> NotifyRider: IPC + Buzzer alert
        NotifyRider --> WaitForPowerOff: Rider must power cycle
    }

    SAFE_STOP --> OFF: Power Button
```

---

## 8. Parametric Diagram — Range Estimation

```mermaid
graph LR
    subgraph Inputs
        SOC["Battery SOC<br/>(%)"]
        CAP["Battery Capacity<br/>(Wh) = 378"]
        EFF["Motor Efficiency<br/>(%) = 85"]
        RIDER_W["Rider Weight<br/>(kg)"]
        SPEED["Avg Speed<br/>(km/h)"]
        GRADE["Road Grade<br/>(%)"]
        WIND["Headwind<br/>(km/h)"]
        TEMP["Ambient Temp<br/>(°C)"]
    end

    subgraph Calculation["Range Calculator"]
        REM_E["Remaining Energy<br/>= SOC × CAP"]
        CONS["Consumption Model<br/>Wh/km = f(speed, weight,<br/>grade, wind, temp)"]
        RANGE["Estimated Range<br/>= Remaining_Energy /<br/>Consumption_Rate"]
    end

    subgraph Output
        RANGE_KM["Range (km)<br/>→ IPC Display"]
    end

    SOC --> REM_E
    CAP --> REM_E
    EFF --> CONS
    RIDER_W --> CONS
    SPEED --> CONS
    GRADE --> CONS
    WIND --> CONS
    TEMP --> CONS
    REM_E --> RANGE
    CONS --> RANGE
    RANGE --> RANGE_KM
```

**Consumption Model (simplified):**
```
Wh_per_km = (Rolling_Resistance × Weight × 9.81 + 
             0.5 × Air_Density × Cd × A × Speed² + 
             Weight × 9.81 × sin(grade)) × 
             Speed / (3600 × Motor_Efficiency)

Where:
  Rolling_Resistance = 0.015 (pneumatic tyre on asphalt)
  Air_Density = 1.225 kg/m³
  Cd = 0.9 (standing rider)
  A = 0.5 m² (frontal area)
```

---

## 9. Requirement Coverage Summary

```mermaid
pie title Requirements by ASIL Level
    "ASIL D (6)" : 6
    "ASIL C (9)" : 9
    "ASIL B (10)" : 10
    "ASIL A (4)" : 4
    "QM (18)" : 18
```

```mermaid
pie title Requirements by Verification Method
    "TEST (37)" : 37
    "DEMONSTRATION (7)" : 7
    "ANALYSIS (1)" : 1
    "INSPECTION (2)" : 2
```

```mermaid
pie title Requirements by Subsystem
    "Vehicle Level (8)" : 8
    "Battery (11)" : 11
    "Motor (10)" : 10
    "Steering (5)" : 5
    "Brake (5)" : 5
    "Tyre (4)" : 4
    "IPC (5)" : 5
    "Suspension (3)" : 3
    "VCU (6)" : 6
```

---

## 10. Next Steps

| Step | Document | Description |
|---|---|---|
| ✅ Done | `01_Systems_Decomposition.md` | Subsystem breakdown |
| ✅ Done | `02_Requirements_Specification.yaml` | 47 formal requirements |
| ✅ Done | `03_SysML_Diagrams.md` | This document (BDD, IBD, Req, UC, Act, Seq, SM) |
| **→ NEXT** | `04_Safety_Analysis.md` | HARA + FMEA |
| Step 5 | Code Implementation | Phase 1: Scaffolding + Message Bus |
