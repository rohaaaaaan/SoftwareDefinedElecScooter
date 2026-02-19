# SDES Blender Digital Twin

## Quick Start

### 1. Open Blender (3.0+)
Open Blender and navigate to the **Scripting** workspace (or open the Text Editor).

### 2. Load the Script
- Click **Open** in the Text Editor
- Navigate to `sdes/blender/sdes_digital_twin.py`
- Click **Open Text**

### 3. Run the Script (Alt+P)
The script will:
- Clear the scene
- Build a procedural electric scooter (wheels, deck, stem, forks, handlebars)
- Set up studio lighting and camera
- Register the SDES panel in the N-panel

### 4. Connect to Live Telemetry
- Press `N` to open the sidebar
- Go to the **SDES** tab
- Click **Connect SDES Telemetry**
- If SDES services are running: real-time animation from ZeroMQ
- If not: demo mode runs automatically

## Requirements

- **Blender 3.0+** (tested on 3.6/4.0)
- **pyzmq** (optional, for live connection):
  ```
  <blender_python>/bin/pip install pyzmq
  ```
  Without pyzmq, the script runs in demo mode.

## What Gets Animated

| Telemetry | 3D Effect |
|-----------|-----------|
| Motor RPM | Wheel rotation speed |
| Steering angle | Fork/handlebar/wheel turn |
| Brake light state | Rear light emission (off/on/flash) |
| Battery SOC | LED strip color (green→yellow→red) |
| Suspension displacement | Fork compression |
| Vehicle state | Overall animation behavior |

## Architecture

```
SDES Services (Python)
    ↓ ZeroMQ PUB/SUB
Blender Modal Operator (20 Hz poll)
    ↓ updates obj.rotation_euler, material.emission
Blender Viewport (real-time 3D)
```
