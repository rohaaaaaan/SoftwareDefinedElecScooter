# 🛴 SDES — Software-Defined Electric Scooter

> A complete Software-Defined Vehicle (SDV) architecture demo built with Ubuntu + Python + ZeroMQ

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![Ubuntu Core](https://img.shields.io/badge/Ubuntu_Core-24-orange.svg)](https://ubuntu.com/core)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## What Is This?

This project architects an **electric scooter as a Software-Defined Vehicle** — the same approach Tesla, BMW, and Rivian use for cars, applied to a standing scooter. Every subsystem (battery, motor, steering, brakes, tyres, suspension) runs as an **independent software service** communicating over a **ZeroMQ message bus**, managed by **systemd**, and packaged as a **snap** for OTA updates.

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                    IPC Dashboard (Web UI)                 │
├──────────────────────────────────────────────────────────┤
│                Vehicle Control Unit (VCU)                 │
│            State Machine │ Safety Manager                │
├──────────────────────────────────────────────────────────┤
│     ZeroMQ Message Bus (PUB/SUB — Topics)                │
├──────┬──────┬──────┬──────┬──────┬──────┬──────┬────────┤
│ BMS  │Motor │Steer │Brake │ Tyre │Susp  │ IPC  │ Conn   │
│      │ ESC  │ Inp. │      │TPMS  │      │      │BLE/WiFi│
├──────┴──────┴──────┴──────┴──────┴──────┴──────┴────────┤
│               Ubuntu Core / Systemd Services             │
├──────────────────────────────────────────────────────────┤
│        Hardware: RPi + VESC + Sensors (Optional)         │
└──────────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# 1. Clone and install
git clone https://github.com/rohan/sdes.git
cd sdes
pip install -e ".[dev]"

# 2. Start the message bus
python -m sdes.core.message_bus &

# 3. Start services (each in a new terminal)
sdes-bms
sdes-motor
sdes-steering
sdes-brake
sdes-tyre
sdes-suspension
sdes-vcu

# 4. Start the dashboard
sdes-ipc
# Open http://localhost:8765 in your browser
```

## Project Structure

```
sdes/
├── config/
│   └── scooter_config.yaml      # Vehicle calibration (all parameters)
├── docs/
│   ├── 01_Systems_Decomposition.md  # 11 subsystems, 50+ components
│   ├── 03_SysML_Diagrams.md         # BDD, IBD, Sequence, State Machines
│   └── 04_Safety_Analysis.md        # HARA, FMEA, FTA, DTCs
├── requirements/
│   └── 02_Requirements_Specification.yaml  # 47 formal requirements
├── src/sdes/
│   ├── core/
│   │   ├── message_bus.py       # ZeroMQ XPUB/XSUB communication
│   │   ├── models.py            # Pydantic data models (all topics)
│   │   ├── config.py            # Config loader with validation
│   │   └── base_service.py      # Abstract base for all services
│   └── services/
│       ├── bms_service.py       # Battery Management System
│       ├── motor_service.py     # Motor/ESC controller
│       ├── steering_service.py  # Throttle, brake, steering angle
│       ├── brake_service.py     # Regen + mechanical braking
│       ├── tyre_service.py      # Speed, pressure, slip detection
│       ├── suspension_service.py # Ride height, vibration
│       ├── vcu_service.py       # Vehicle Control Unit (orchestrator)
│       └── ipc_service.py       # Web dashboard
├── systemd/                     # Service unit files
├── snap/                        # Snap packaging for OTA
├── tests/                       # pytest test suite
└── pyproject.toml               # Python project config
```

## Safety Highlights

- **ASIL D**: 7-layer defense against unintended acceleration
- **ASIL C**: Dual speed enforcement (VCU + ESC)
- **ASIL B**: Hardware watchdog → motor kill on VCU crash
- **24 Diagnostic Trouble Codes** with severity and actions
- **Mechanical brake always available** (no electronics dependency)

## Technologies

| Technology | Role |
|---|---|
| **Python 3.10+** | All service implementations |
| **ZeroMQ** | Inter-service messaging (PUB/SUB) |
| **Pydantic** | Data validation and serialization |
| **systemd** | Service lifecycle management |
| **Snap** | Packaging and OTA updates |
| **Ubuntu Core** | Target embedded Linux OS |
| **WebSockets** | Dashboard real-time display |

## Standards Followed

| Standard | Application |
|---|---|
| ISO 26262 | Functional safety (HARA, ASIL allocation) |
| ISO 15288 | Systems engineering (decomposition) |
| ISO 29148 | Requirements engineering |
| SysML v2 | System modeling diagrams |

---

*Built as a portfolio project demonstrating SDV architecture for the Canonical Solutions Architect for Automotive role.*
