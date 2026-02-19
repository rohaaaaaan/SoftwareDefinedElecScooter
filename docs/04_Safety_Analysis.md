# 🛡️ SDES — Safety Analysis (HARA + FMEA)

| Document ID | SDES-SA-001 |
|---|---|
| Version | 1.0 |
| Author | Rohan (Solutions Architect) |
| Date | 2026-02-16 |
| Status | DRAFT |
| Standard | ISO 26262:2018 (Road vehicles — Functional safety) |
| Traceability | SDES-SDD-001, SDES-REQ-001, SDES-SML-001 |

---

## 1. Scope & Methodology

### 1.1 Purpose
This document performs a **Hazard Analysis and Risk Assessment (HARA)** per ISO 26262 Part 3, and a **Failure Mode and Effects Analysis (FMEA)** for all SDES subsystems. The output is:
- Identified hazardous events
- ASIL classifications
- Safety goals
- Safety mechanisms (countermeasures)
- FMEA with severity, occurrence, detection ratings

### 1.2 Item Definition

| Parameter | Value |
|---|---|
| Item | Standing Electric Scooter (SDES) |
| Operating Environment | Urban roads, bike lanes, sidewalks |
| Max Speed | 25 km/h (EU) / 32 km/h (US) |
| Rider | Single adult, standing position |
| Weather | Dry and wet conditions, -10°C to 45°C |
| Traffic | Mixed with pedestrians, cyclists, vehicles |

### 1.3 ISO 26262 Risk Parameters

| Parameter | Level | Description |
|---|---|---|
| **Severity (S)** | S0 | No injuries |
| | S1 | Light/moderate injuries |
| | S2 | Severe injuries (survival probable) |
| | S3 | Life-threatening / fatal injuries |
| **Exposure (E)** | E0 | Incredible |
| | E1 | Very low probability |
| | E2 | Low probability |
| | E3 | Medium probability |
| | E4 | High probability |
| **Controllability (C)** | C0 | Controllable in general |
| | C1 | Simply controllable |
| | C2 | Normally controllable |
| | C3 | Difficult to control or uncontrollable |

### 1.4 ASIL Determination Matrix

| | C1 | C2 | C3 |
|---|---|---|---|
| **S1, E1** | QM | QM | QM |
| **S1, E2** | QM | QM | QM |
| **S1, E3** | QM | QM | ASIL A |
| **S1, E4** | QM | ASIL A | ASIL B |
| **S2, E1** | QM | QM | QM |
| **S2, E2** | QM | QM | ASIL A |
| **S2, E3** | QM | ASIL A | ASIL B |
| **S2, E4** | ASIL A | ASIL B | ASIL C |
| **S3, E1** | QM | QM | ASIL A |
| **S3, E2** | QM | ASIL A | ASIL B |
| **S3, E3** | ASIL A | ASIL B | ASIL C |
| **S3, E4** | ASIL B | ASIL C | ASIL D |

---

## 2. Hazard Analysis and Risk Assessment (HARA)

### 2.1 Operational Situations

| ID | Situation | Description | Probability |
|---|---|---|---|
| OS-01 | Urban riding | Riding on paved road/bike lane, 15-25 km/h, traffic present | Very High |
| OS-02 | Intersection | Crossing road at intersection, traffic from sides | High |
| OS-03 | Downhill | Descending slope >5%, speed building | Medium |
| OS-04 | Wet surface | Riding on wet/slippery pavement | Medium |
| OS-05 | Crowded area | Low speed riding near pedestrians | High |
| OS-06 | Startup/parking | Stationary or just starting, near people | High |
| OS-07 | Night riding | Low visibility, headlight required | Medium |
| OS-08 | Charging | Vehicle stationary, connected to charger | Low |

### 2.2 Hazard Identification

| Hazard ID | Hazard Description | Caused By | Operational Situation |
|---|---|---|---|
| **H-01** | **Unintended acceleration** | Stuck throttle, software fault, sensor error | OS-01, OS-05, OS-06 |
| **H-02** | **Loss of propulsion** (unexpected stop) | Motor failure, BMS cutoff, ESC fault | OS-01, OS-02, OS-03 |
| **H-03** | **Unintended motor engagement while folded** | Fold sensor failure, software bypass | OS-06 |
| **H-04** | **Loss of braking** (regen failure) | ESC fault, software error, BMS disconnect | OS-01, OS-02, OS-03 |
| **H-05** | **Excessive speed** (speed limiter failure) | ESC bypass, configuration error, sensor spoof | OS-01, OS-02, OS-03 |
| **H-06** | **Battery thermal runaway** | BMS failure, short circuit, overcharge | OS-01, OS-06, OS-08 |
| **H-07** | **Electric shock** | Insulation failure, water ingress, charger fault | OS-08 |
| **H-08** | **Loss of steering control** | Excessive speed in turn, tyre blowout, suspension failure | OS-01, OS-02 |
| **H-09** | **Unintended regen braking** | Software fault applies max regen without input | OS-01, OS-03 |
| **H-10** | **Incorrect speed display** | Sensor fault, software bug → rider unaware of true speed | OS-01, OS-03 |
| **H-11** | **Tyre blowout at speed** | Under-inflation, puncture, overload | OS-01, OS-03 |
| **H-12** | **Software hang / VCU crash** | OS crash, memory leak, deadlock | OS-01, OS-02, OS-03 |

### 2.3 HARA Table — Risk Assessment & ASIL Allocation

| Hazard ID | Hazard | Op. Sit. | Severity | Exposure | Controllability | **ASIL** | Safety Goal |
|---|---|---|---|---|---|---|---|
| **H-01** | Unintended acceleration | OS-05 (crowd) | **S3** (pedestrian collision) | **E4** (common scenario) | **C2** (rider can jump off) | **ASIL C** | SG-01 |
| **H-01** | Unintended acceleration | OS-06 (startup) | **S3** (collision at parking) | **E4** (every startup) | **C3** (unexpected, near people) | **ASIL D** | SG-01 |
| **H-02** | Loss of propulsion | OS-02 (intersection) | **S2** (stranded in traffic) | **E3** (intersections) | **C2** (rider can push off) | **ASIL A** | SG-02 |
| **H-03** | Motor while folded | OS-06 (handling) | **S2** (hand/foot injury) | **E3** (folding events) | **C3** (unexpected, hands on mechanism) | **ASIL B** | SG-03 |
| **H-04** | Loss of regen braking | OS-03 (downhill) | **S3** (high speed, no brake) | **E3** (hills exist) | **C2** (front disc available) | **ASIL B** | SG-04 |
| **H-04** | Loss of regen braking | OS-02 (intersection) | **S3** (collision) | **E3** | **C3** (requires fast reaction) | **ASIL C** | SG-04 |
| **H-05** | Excessive speed | OS-01 (urban) | **S3** (collision at excess speed) | **E4** (always riding) | **C2** (rider can brake) | **ASIL C** | SG-05 |
| **H-06** | Thermal runaway | OS-01 (riding) | **S3** (fire, burns) | **E2** (rare event) | **C3** (fire is uncontrollable) | **ASIL B** | SG-06 |
| **H-06** | Thermal runaway | OS-08 (charging) | **S3** (fire at home) | **E2** (during charge) | **C3** (unattended charging) | **ASIL B** | SG-06 |
| **H-07** | Electric shock | OS-08 (charging) | **S2** (shock injury) | **E2** (rare insulation fail) | **C2** (can release charger) | **QM** | SG-07 |
| **H-08** | Loss of steering | OS-02 (intersection) | **S3** (collision) | **E2** (mechanical failure rare) | **C3** (no time to react) | **ASIL B** | SG-08 |
| **H-09** | Unintended regen | OS-03 (downhill) | **S2** (rider thrown forward) | **E2** (software fault rare) | **C2** (rider can brace) | **QM** | SG-09 |
| **H-10** | Wrong speed display | OS-01 (urban) | **S2** (speeding unaware) | **E3** (sensor faults) | **C2** (rider feels speed) | **ASIL A** | SG-10 |
| **H-11** | Tyre blowout | OS-01 (urban, 25km/h) | **S2** (loss of control) | **E2** (rare, with TPMS) | **C2** (rider can brace) | **QM** | SG-11 |
| **H-12** | VCU software crash | OS-01 (urban) | **S3** (loss of all control) | **E3** (software bugs) | **C2** (rider can coast/jump) | **ASIL B** | SG-12 |

---

## 3. Safety Goals

| SG ID | Safety Goal | ASIL | Derived From | Safe State |
|---|---|---|---|---|
| **SG-01** | The SDES shall prevent unintended acceleration under all conditions | **ASIL D** | H-01 | Motor OFF, torque = 0 |
| **SG-02** | The SDES shall ensure graceful degradation on loss of propulsion | **ASIL A** | H-02 | Allow coast to stop, IPC warning |
| **SG-03** | The SDES shall prevent motor engagement when folded | **ASIL B** | H-03 | Motor disabled until unfold confirmed |
| **SG-04** | The SDES shall maintain braking capability at all times | **ASIL C** | H-04 | Front mechanical brake always available (diverse redundancy) |
| **SG-05** | The SDES shall enforce speed limits under all conditions | **ASIL C** | H-05 | Speed limiting at ESC level + VCU level (dual enforcement) |
| **SG-06** | The SDES shall prevent battery thermal runaway | **ASIL B** | H-06 | Battery disconnect, contactor open |
| **SG-07** | The SDES shall prevent electric shock during charging | **QM** | H-07 | Double insulation, GFCI |
| **SG-08** | The SDES shall maintain structural integrity of steering | **ASIL B** | H-08 | Mechanical design + inspection intervals |
| **SG-09** | The SDES shall prevent unintended regenerative braking | **QM** | H-09 | Regen only on brake input or throttle release |
| **SG-10** | The SDES shall display accurate speed information | **ASIL A** | H-10 | Cross-validated dual speed source |
| **SG-11** | The SDES shall mitigate tyre failure risk | **QM** | H-11 | TPMS monitoring + speed reduction |
| **SG-12** | The SDES shall maintain safe state on VCU software failure | **ASIL B** | H-12 | Hardware watchdog → motor kill |

### Safety Goal Traceability to Requirements

```mermaid
graph LR
    SG01["SG-01: No unintended accel<br/>ASIL D"] --> R1["REQ-MOT-009<br/>Stuck throttle detect"]
    SG01 --> R2["REQ-STR-002<br/>Throttle validation"]
    SG01 --> R3["REQ-STR-001<br/>Throttle signal range"]

    SG03["SG-03: No motor when folded<br/>ASIL B"] --> R4["REQ-STR-005<br/>Fold state detection"]

    SG04["SG-04: Maintain braking<br/>ASIL C"] --> R5["REQ-BRK-001<br/>Stopping distance"]
    SG04 --> R6["REQ-BRK-002<br/>Mech brake independence"]
    SG04 --> R7["REQ-BRK-003<br/>Blended braking"]

    SG05["SG-05: Speed limits<br/>ASIL C"] --> R8["REQ-VEH-001<br/>Max speed"]
    SG05 --> R9["REQ-MOT-005<br/>Speed modes"]

    SG06["SG-06: No thermal runaway<br/>ASIL B"] --> R10["REQ-BAT-004<br/>Over-V protect"]
    SG06 --> R11["REQ-BAT-006<br/>Over-temp shutdown"]
    SG06 --> R12["REQ-BAT-009<br/>Short circuit detect"]

    SG12["SG-12: Safe on VCU crash<br/>ASIL B"] --> R13["REQ-VCU-001<br/>Watchdog"]
    SG12 --> R14["REQ-VCU-002<br/>Service health"]

    style SG01 fill:#ff4444,color:#fff
    style SG04 fill:#ff8800,color:#fff
    style SG05 fill:#ff8800,color:#fff
    style SG06 fill:#ffaa00,color:#000
    style SG03 fill:#ffaa00,color:#000
    style SG12 fill:#ffaa00,color:#000
```

---

## 4. Fault Tree Analysis (FTA)

### 4.1 FTA: Unintended Acceleration (H-01) — Top Event

```mermaid
graph TD
    TOP["⚠️ UNINTENDED<br/>ACCELERATION<br/>(Top Event)"]

    TOP --> OR1["OR Gate"]

    OR1 --> F1["Stuck Throttle<br/>Signal"]
    OR1 --> F2["Software Torque<br/>Command Error"]
    OR1 --> F3["ESC Hardware<br/>Fault"]

    F1 --> OR2["OR Gate"]
    OR2 --> F1A["Mechanical jam<br/>in throttle lever"]
    OR2 --> F1B["Wiring short<br/>(signal to VCC)"]
    OR2 --> F1C["Potentiometer<br/>drift/failure"]

    F2 --> OR3["OR Gate"]
    OR3 --> F2A["VCU software bug<br/>(wrong torque calc)"]
    OR3 --> F2B["Message bus<br/>delivers stale command"]
    OR3 --> F2C["State machine<br/>enters DRIVE incorrectly"]

    F3 --> OR4["OR Gate"]
    OR4 --> F3A["MOSFET short<br/>in ESC"]
    OR4 --> F3B["FOC algorithm<br/>runaway"]

    style TOP fill:#ff0000,color:#fff
    style F1 fill:#ff6666,color:#fff
    style F2 fill:#ff6666,color:#fff
    style F3 fill:#ff6666,color:#fff
```

**Safety Mechanisms for H-01:**

| Fault | Safety Mechanism | Type | Coverage |
|---|---|---|---|
| F1A/F1B/F1C: Stuck throttle | Dual throttle ADC reading validation (REQ-STR-002) | Detection | 99% |
| F1A/F1B/F1C: Stuck throttle | Throttle-at-boot check — reject non-zero throttle at startup (REQ-MOT-009) | Prevention | 100% at startup |
| F1C: Pot drift | Throttle signal range validation: 0V = FAULT, 0.5-3.0V = valid (REQ-STR-001) | Detection | 95% |
| F2A: Software bug | VCU watchdog timer (REQ-VCU-001) — co-processor kills motor on hang | Mitigation | 99% |
| F2B: Stale command | Message timestamp validation — reject messages >200ms old | Detection | 99% |
| F2C: Wrong state | State machine formal verification via unit tests (REQ-VEH-006) | Prevention | High |
| F3A: MOSFET short | ESC hardware overcurrent shutdown (independent of software) | HW Safety | 99.9% |

### 4.2 FTA: Battery Thermal Runaway (H-06) — Top Event

```mermaid
graph TD
    TOP2["🔥 BATTERY THERMAL<br/>RUNAWAY<br/>(Top Event)"]

    TOP2 --> OR5["OR Gate"]

    OR5 --> FA["Overcharge"]
    OR5 --> FB["External<br/>Short Circuit"]
    OR5 --> FC["Internal<br/>Short Circuit"]
    OR5 --> FD["Over-Temperature<br/>(ambient)"]

    FA --> AND1["AND Gate"]
    AND1 --> FA1["BMS cell voltage<br/>monitor failure"]
    AND1 --> FA2["Charger output<br/>unregulated"]

    FB --> OR6["OR Gate"]
    OR6 --> FB1["Wiring damage<br/>(vibration/wear)"]
    OR6 --> FB2["Water ingress<br/>(IP seal fail)"]
    OR6 --> FB3["Crash impact<br/>deforms pack"]

    FC --> OR7["OR Gate"]
    OR7 --> FC1["Manufacturing<br/>defect in cell"]
    OR7 --> FC2["Dendrite growth<br/>(aging)"]

    FD --> AND2["AND Gate"]
    AND2 --> FD1["Ambient > 50°C<br/>(e.g. left in sun)"]
    AND2 --> FD2["BMS temp sensor<br/>failure"]

    style TOP2 fill:#ff0000,color:#fff
```

**Safety Mechanisms for H-06:**

| Fault | Safety Mechanism | Req ID |
|---|---|---|
| Overcharge | Per-cell overvoltage disconnect (100ms) | REQ-BAT-004 |
| Overcharge | BMS + independent charger cutoff (dual path) | REQ-BAT-004 |
| Short circuit | <10ms disconnect via BMS MOSFET | REQ-BAT-009 |
| Over-temperature | 60°C thermal cutoff, 4 temp zones | REQ-BAT-006 |
| Charging | CC-CV profile enforced by BMS | REQ-BAT-008 |
| Aging | SOH monitoring + charge cycle logging | REQ-BAT-010 |

---

## 5. Failure Mode and Effects Analysis (FMEA)

### FMEA Rating Scales

**Severity (S):** 1 = No effect → 10 = Hazardous without warning
**Occurrence (O):** 1 = <1 in 1,500,000 → 10 = >100 in 1,000
**Detection (D):** 1 = Almost certain detection → 10 = No detection possible
**RPN = S × O × D** (Risk Priority Number, action needed if RPN > 100)

### 5.1 Battery System FMEA

| ID | Component | Failure Mode | Effect on Vehicle | S | Cause | O | Current Controls | D | **RPN** | Recommended Action |
|---|---|---|---|---|---|---|---|---|---|---|
| FM-BAT-01 | BMS IC | Loss of cell voltage measurement | Cannot detect over/under voltage | 9 | IC failure, wiring open | 2 | Redundant measurement path | 3 | **54** | Add secondary voltage check via ESC |
| FM-BAT-02 | BMS IC | SOC calculation drift | Incorrect range display, rider stranded | 4 | Algorithm error, calibration | 3 | Periodic recalibration | 4 | **48** | Coulomb counting + OCV correction |
| FM-BAT-03 | Temp sensor | Open circuit (reads 0°C) | Fails to detect overheating | 9 | Wire break, corrosion | 2 | Out-of-range detection | 2 | **36** | Sensor rationality check |
| FM-BAT-04 | Temp sensor | Short circuit (reads max) | False over-temp shutdown | 3 | Water ingress, vibration | 3 | Plausibility check vs ambient | 2 | **18** | Cross-check with BMS IC temp |
| FM-BAT-05 | Main contactor | Fails to open (welded) | Cannot disconnect pack in fault | 10 | Overcurrent welding | 1 | Pre-charge limits inrush | 5 | **50** | Add secondary contactor (series) |
| FM-BAT-06 | Main contactor | Fails to close | No power to vehicle | 3 | Coil open circuit | 2 | Startup self-test detects | 1 | **6** | Accept — detected and non-hazardous |
| FM-BAT-07 | Cell pack | Cell internal short | Thermal runaway, fire | 10 | Manufacturing defect, dendrite | 1 | BMS temp + voltage monitoring | 3 | **30** | Cell selection + incoming QC |
| FM-BAT-08 | Charge port | Charger overvoltage | Overcharge cells | 8 | Non-OEM charger used | 3 | BMS overvoltage cutoff | 2 | **48** | Charger authentication + BMS limit |

### 5.2 Motor System FMEA

| ID | Component | Failure Mode | Effect on Vehicle | S | Cause | O | Current Controls | D | **RPN** | Recommended Action |
|---|---|---|---|---|---|---|---|---|---|---|
| FM-MOT-01 | ESC MOSFET | Short circuit (phase-to-bus) | Uncontrolled motor torque | 9 | Overcurrent, voltage spike | 1 | HW overcurrent trip + fuse | 2 | **18** | Desaturation detection |
| FM-MOT-02 | ESC MOSFET | Open circuit | Loss of motor drive (1 phase) | 5 | Thermal stress | 2 | Motor stall detection | 3 | **30** | ESC health monitoring |
| FM-MOT-03 | Hall sensor | Intermittent signal | Jerky motor operation, vibration | 5 | Connector vibration | 4 | Sensorless FOC fallback | 2 | **40** | Auto-switch to sensorless mode |
| FM-MOT-04 | Hall sensor | Permanent failure (stuck) | ESC cannot commutate | 6 | Sensor burnout | 2 | Sensorless fallback | 2 | **24** | Startup self-test checks halls |
| FM-MOT-05 | Motor winding | Short between turns | Reduced power, overheating | 6 | Insulation breakdown (heat) | 1 | Motor temp monitoring | 3 | **18** | Derating curve enforcement |
| FM-MOT-06 | Motor bearing | Seizure | Locked wheel, sudden stop | 8 | Lack of lubrication, water | 1 | Unusual current spike detection | 5 | **40** | Maintenance interval spec |
| FM-MOT-07 | ESC firmware | Torque calculation overflow | Commanded max torque unintended | 9 | Software bug | 2 | VCU validates ESC response | 3 | **54** | Software FMEA + code review |
| FM-MOT-08 | Speed sensor | Reports 0 (dead sensor) | VCU thinks stationary, allows accel | 7 | Wire break | 2 | Cross-validate rear vs front | 2 | **28** | Dual speed source comparison |

### 5.3 Steering / Input System FMEA

| ID | Component | Failure Mode | Effect on Vehicle | S | Cause | O | Current Controls | D | **RPN** | Recommended Action |
|---|---|---|---|---|---|---|---|---|---|---|
| FM-STR-01 | Throttle pot | Output stuck high (100%) | Unintended full acceleration | 10 | Mechanical jam, wiring short | 2 | Dual ADC validation | 1 | **20** | Throttle-at-boot rejection |
| FM-STR-02 | Throttle pot | Output stuck low (0%) | No throttle response | 2 | Wiring open | 3 | Self-test detects | 1 | **6** | Accept — fail-safe |
| FM-STR-03 | Throttle pot | Erratic / noisy signal | Jerky acceleration | 5 | Worn pot, EMI | 4 | Signal filtering + rate limit | 2 | **40** | Moving average filter + slew rate |
| FM-STR-04 | Brake lever switch | Stuck open (not pressed) | VCU does not know braking → no regen | 5 | Spring fatigue | 2 | Analog brake signal backup | 2 | **20** | Analog + digital redundancy |
| FM-STR-05 | Brake lever switch | Stuck closed (always pressed) | Motor permanently disabled | 3 | Contamination, ice | 2 | Plausibility: speed > 0 but brake ON? | 2 | **12** | Time-based override with warning |
| FM-STR-06 | Fold sensor | Reports "unfolded" when folded | Motor engages while handling | 9 | Magnet dislodged, sensor fail | 2 | Secondary check: accelerometer (tilt) | 3 | **54** | Dual fold detection |
| FM-STR-07 | Steering angle | Drift / offset | Speed limit in turns triggered falsely | 3 | Calibration drift | 3 | Periodic recalibration prompt | 4 | **36** | Calibration at startup (centered = 0°) |

### 5.4 Brake System FMEA

| ID | Component | Failure Mode | Effect on Vehicle | S | Cause | O | Current Controls | D | **RPN** | Recommended Action |
|---|---|---|---|---|---|---|---|---|---|---|
| FM-BRK-01 | Front disc brake | Cable snaps | Loss of front braking | 8 | Wear, corrosion | 1 | Rider inspection (visible cable) | 6 | **48** | Maintenance interval + visual wear indicator |
| FM-BRK-02 | Front disc pad | Worn to metal | Reduced braking, noise | 6 | Normal wear | 3 | IPC maintenance reminder (by odo) | 3 | **54** | Odometer-triggered service alert |
| FM-BRK-03 | Regen braking | ESC refuses regen command | Loss of rear braking | 7 | ESC fault, BMS blocks regen | 2 | Front disc still available (independent) | 2 | **28** | Brake plausibility check (REQ-BRK-005) |
| FM-BRK-04 | Brake light LED | LED open (burned out) | Following vehicles unaware of braking | 4 | LED end of life | 2 | Startup self-test (LED flash) | 3 | **24** | LED health check at power-on |

### 5.5 VCU / Software FMEA

| ID | Component | Failure Mode | Effect on Vehicle | S | Cause | O | Current Controls | D | **RPN** | Recommended Action |
|---|---|---|---|---|---|---|---|---|---|---|
| FM-VCU-01 | Main SoC | Complete hang (kernel panic) | All software stops | 9 | Memory corruption, bug | 2 | HW watchdog (safety MCU kills motor) | 1 | **18** | Watchdog + safe state procedure |
| FM-VCU-02 | Main SoC | Partial hang (one service freezes) | One subsystem unresponsive | 7 | Deadlock, resource exhaustion | 3 | Systemd restart + VCU health monitor | 2 | **42** | Per-service watchdog (REQ-VCU-002) |
| FM-VCU-03 | ZeroMQ bus | Message lost | Stale data used for control | 6 | Queue overflow, buffer full | 3 | Timestamp-based stale detection | 2 | **36** | Message age validation |
| FM-VCU-04 | ZeroMQ bus | Complete failure | Services cannot communicate | 8 | Process crash, port conflict | 2 | Watchdog detects no heartbeats | 2 | **32** | Bus health monitoring |
| FM-VCU-05 | OTA update | Bad update bricked system | Vehicle inoperable | 5 | Corrupt package, bug in new version | 2 | Snap transactional rollback | 1 | **10** | Automatic rollback (snap revert) |
| FM-VCU-06 | Config file | Corrupted config | Wrong speed limits, parameters | 7 | File system error, bad OTA | 2 | Config checksum validation at boot | 2 | **28** | Fallback to known-good default config |

---

## 6. Safety Mechanism Summary

### 6.1 Architecture of Safety Mechanisms

```mermaid
graph TB
    subgraph L3["Level 3: Hardware Safety (Independent)"]
        HW1["🔴 Safety MCU Watchdog<br/>200ms timeout → Motor Kill"]
        HW2["🔴 ESC HW Overcurrent<br/>Hardware fuse + MOSFET desat"]
        HW3["🔴 BMS HW Contactor<br/>Independent thermal cutoff"]
        HW4["🔴 Mechanical Front Brake<br/>Cable-actuated, no electronics"]
    end

    subgraph L2["Level 2: Software Safety (VCU)"]
        SW1["🟡 Service Health Monitor<br/>500ms heartbeat check"]
        SW2["🟡 Throttle Validation<br/>Dual ADC, range check"]
        SW3["🟡 State Machine<br/>Formal transitions"]
        SW4["🟡 Speed Cross-Validation<br/>Front vs Rear wheel"]
        SW5["🟡 Message Age Validation<br/>Reject stale >200ms"]
    end

    subgraph L1["Level 1: Application Safety"]
        AP1["🟢 BMS Cell Monitor<br/>Over/Under V, Temp"]
        AP2["🟢 Motor Temp Derating<br/>Linear reduction 80-120°C"]
        AP3["🟢 Brake Plausibility<br/>Lever vs deceleration"]
        AP4["🟢 TPMS Alerts<br/>Low pressure warning"]
        AP5["🟢 DTC Logger<br/>All faults recorded"]
    end

    subgraph L0["Level 0: Operational Safety"]
        OP1["⚪ Startup Self-Test<br/>All subsystem check"]
        OP2["⚪ OTA Rollback<br/>Snap revert on bad update"]
        OP3["⚪ Maintenance Alerts<br/>Odometer-based service"]
    end

    L3 --- L2
    L2 --- L1
    L1 --- L0
```

### 6.2 Defense-in-Depth: Unintended Acceleration (SG-01, ASIL D)

| Layer | Mechanism | Independent? | Detects | Acts |
|---|---|---|---|---|
| **Layer 1** | Throttle signal range check (0V = fault) | Yes (analog) | Open/short circuit | Reject signal |
| **Layer 2** | Dual ADC reading comparison (10% tolerance) | Yes (SW) | Sensor drift/error | Enter FAULT |
| **Layer 3** | Throttle-at-boot check (must be 0 at startup) | Yes (SW) | Stuck throttle | Block DRIVE state |
| **Layer 4** | VCU state machine (must be in READY → DRIVE) | Yes (SW) | Invalid transition | Ignore command |
| **Layer 5** | Safety MCU watchdog (200ms heartbeat) | Yes (HW) | VCU hang/runaway | Kill motor power |
| **Layer 6** | ESC hardware overcurrent trip | Yes (HW) | MOSFET short | Fuse blows |
| **Layer 7** | Rider jumps off / mechanical brake | Yes (human) | All electronic fails | Physical force |

> **Interview Gold:** *"For our highest ASIL D hazard — unintended acceleration — I designed 7 independent defense layers, ensuring no single point of failure can cause the hazard. This follows ISO 26262 'freedom from interference' and 'independence of safety mechanisms'."*

---

## 7. Diagnostic Trouble Codes (DTC) Catalog

| DTC Code | Subsystem | Description | Severity | Action |
|---|---|---|---|---|
| DTC-BAT-001 | Battery | Cell over-voltage (>4.25V) | CRITICAL | Disconnect pack |
| DTC-BAT-002 | Battery | Cell under-voltage (<2.8V) | CRITICAL | Motor shutdown |
| DTC-BAT-003 | Battery | Pack over-temperature (>60°C) | CRITICAL | Disconnect pack |
| DTC-BAT-004 | Battery | Over-current (>30A for >5s) | WARNING | Reduce power |
| DTC-BAT-005 | Battery | Cell imbalance (>100mV delta) | INFO | Schedule balance |
| DTC-BAT-006 | Battery | SOH degraded (<80%) | INFO | Display warning |
| DTC-MOT-001 | Motor | Stuck throttle at boot | CRITICAL | Block DRIVE |
| DTC-MOT-002 | Motor | Motor over-temp (>120°C) | CRITICAL | Motor cutoff |
| DTC-MOT-003 | Motor | Motor over-temp derating (>80°C) | WARNING | Reduce power |
| DTC-MOT-004 | Motor | Hall sensor fault | WARNING | Switch sensorless |
| DTC-MOT-005 | Motor | ESC communication loss | CRITICAL | Motor shutdown |
| DTC-STR-001 | Steering | Throttle signal out of range | CRITICAL | Reject throttle |
| DTC-STR-002 | Steering | Dual ADC mismatch (>10%) | CRITICAL | Enter FAULT |
| DTC-STR-003 | Steering | Fold sensor disagree | CRITICAL | Block DRIVE |
| DTC-BRK-001 | Brake | Brake plausibility fail | WARNING | Display warning |
| DTC-BRK-002 | Brake | Regen unavailable | WARNING | Warn rider |
| DTC-TYR-001 | Tyre | Low pressure (<35 PSI) | WARNING | Display warning |
| DTC-TYR-002 | Tyre | Critical pressure (<25 PSI) | WARNING | Limit speed 15km/h |
| DTC-TYR-003 | Tyre | Wheel slip detected | INFO | Reduce torque |
| DTC-VCU-001 | VCU | Service unresponsive (>500ms) | CRITICAL | Enter FAULT |
| DTC-VCU-002 | VCU | Watchdog reset occurred | CRITICAL | Log + self-test |
| DTC-VCU-003 | VCU | Config checksum mismatch | WARNING | Use defaults |
| DTC-VCU-004 | VCU | Message bus failure | CRITICAL | Enter FAULT |
| DTC-IPC-001 | IPC | Display communication lost | INFO | Buzzer backup |

---

## 8. HARA / FMEA Summary Dashboard

### RPN Heatmap (Top 10 Highest Risk Items)

| Rank | ID | Component | Failure Mode | **RPN** | Status |
|---|---|---|---|---|---|
| 1 | FM-STR-06 | Fold sensor | Reports unfolded when folded | **54** | ⚠️ Action: Add dual detection |
| 2 | FM-MOT-07 | ESC firmware | Torque overflow | **54** | ⚠️ Action: SW FMEA + code review |
| 3 | FM-BAT-01 | BMS IC | Loss of voltage measurement | **54** | ⚠️ Action: Redundant path |
| 4 | FM-BRK-02 | Front disc pad | Worn to metal | **54** | ⚠️ Action: Odo-based alert |
| 5 | FM-BAT-05 | Main contactor | Fails to open (welded) | **50** | ⚠️ Action: Series contactor |
| 6 | FM-BAT-08 | Charge port | Charger overvoltage | **48** | ⚠️ Action: Authentication |
| 7 | FM-BRK-01 | Brake cable | Cable snaps | **48** | ⚠️ Action: Visual wear indicator |
| 8 | FM-BAT-02 | BMS IC | SOC drift | **48** | Monitor: OCV recalibration |
| 9 | FM-VCU-02 | Main SoC | Partial hang (service freeze) | **42** | ⚠️ Action: Per-service watchdog |
| 10 | FM-STR-03 | Throttle pot | Erratic signal | **40** | ⚠️ Action: Filter + slew rate |

> All items with RPN > 40 have recommended actions. None exceed RPN 100 due to existing safety mechanisms.

---

## 9. Next Steps

| Step | Document | Status |
|---|---|---|
| ✅ | `01_Systems_Decomposition.md` | Complete |
| ✅ | `02_Requirements_Specification.yaml` | Complete |
| ✅ | `03_SysML_Diagrams.md` | Complete |
| ✅ | `04_Safety_Analysis.md` | Complete (this document) |
| **→ NEXT** | Code Implementation — Phase 1 | Project scaffold + Message Bus + Config |
