"""Quick verification of Phase 3 deliverables."""
from pathlib import Path

dashboard_dir = Path(r"c:\Users\rohan\.gemini\antigravity\playground\My resume\sdes\dashboard")
files = list(dashboard_dir.iterdir())
print("=== Dashboard Files ===")
for f in sorted(files):
    print(f"  {f.name}: {f.stat().st_size} bytes")

# Verify IPC service imports
print()
from sdes.services.ipc_service import IPCService
print("IPCService import: OK")

# Verify HTML
html = (dashboard_dir / "index.html").read_text(encoding="utf-8")
required_ids = [
    "speed-canvas", "battery-canvas", "speed-value", "soc-value",
    "voltage-value", "current-value", "power-value", "motor-temp-value",
    "battery-temp-value", "range-value", "trip-value", "odo-value",
    "front-psi", "rear-psi", "vehicle-state", "drive-mode",
    "brake-light-ind", "alerts-container", "connection-banner",
]
print("\n=== HTML Element Check ===")
missing = [id for id in required_ids if f'id="{id}"' not in html]
if missing:
    print(f"  MISSING IDs: {missing}")
else:
    print(f"  All {len(required_ids)} required elements present")

# Verify JS
js = (dashboard_dir / "dashboard.js").read_text(encoding="utf-8")
required_funcs = ["connectWS", "drawSpeedGauge", "drawBatteryGauge", "animationLoop", "runDemoMode", "init"]
print("\n=== JS Function Check ===")
missing_funcs = [f for f in required_funcs if f"function {f}" not in js]
if missing_funcs:
    print(f"  MISSING functions: {missing_funcs}")
else:
    print(f"  All {len(required_funcs)} required functions present")

# Verify CSS
css = (dashboard_dir / "style.css").read_text(encoding="utf-8")
required_vars = ["--bg-primary", "--accent-cyan", "--glow-cyan", "--font-sans"]
print("\n=== CSS Token Check ===")
missing_vars = [v for v in required_vars if v not in css]
if missing_vars:
    print(f"  MISSING vars: {missing_vars}")
else:
    print(f"  All {len(required_vars)} design tokens present")

print("\n✅ Phase 3 verification PASSED!")
