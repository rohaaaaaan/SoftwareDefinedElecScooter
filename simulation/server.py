"""
SDES Simulation IDE — FastAPI Server
========================================
Serves the web UI and provides APIs for:
  - Simulation control (start/stop, speed, scenarios)
  - Real-time telemetry via WebSocket
  - Document reading/editing (markdown files)
  - Source code browsing
  - Config reading/editing
"""

import os
import json
import asyncio
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel

from simulation.sim_engine import SimulationEngine
from simulation.scenario_profiles import PROFILE_CATALOG

# ---------- Config ----------
PROJECT_ROOT = Path(__file__).parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
SRC_DIR = PROJECT_ROOT / "src"
CONFIG_DIR = PROJECT_ROOT / "config"
STATIC_DIR = Path(__file__).parent / "static"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [sim-server] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("sdes.sim_server")

# ---------- App ----------
app = FastAPI(title="SDES Simulation IDE", version="1.0")
engine = SimulationEngine()

# Serve static files (HTML, CSS, JS)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.on_event("startup")
async def startup_event():
    """Start the simulation engine on server startup."""
    logger.info("Auto-starting simulation engine...")
    engine.start()


# =====================================================================
# Pages
# =====================================================================

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    """Serve the main SPA page."""
    index_file = STATIC_DIR / "index.html"
    return FileResponse(str(index_file))


# =====================================================================
# Simulation Control API
# =====================================================================

@app.post("/api/sim/start")
async def sim_start():
    """Start the simulation."""
    engine.start()
    return {"status": "running"}


@app.post("/api/sim/stop")
async def sim_stop():
    """Stop the simulation."""
    engine.stop()
    return {"status": "stopped"}


@app.post("/api/sim/pause")
async def sim_pause():
    """Toggle pause."""
    engine.paused = not engine.paused
    return {"paused": engine.paused}


@app.get("/api/sim/status")
async def sim_status():
    """Get simulation status."""
    return engine.get_snapshot()


# =====================================================================
# Scenario API
# =====================================================================

class ScenarioPayload(BaseModel):
    blocks: list[dict]


@app.get("/api/sim/profiles")
async def list_profiles():
    """List available profile blocks for the scenario palette."""
    return {"profiles": PROFILE_CATALOG}


@app.post("/api/sim/scenario")
async def load_scenario(body: ScenarioPayload):
    """Load a scenario (list of profile blocks with params)."""
    engine.load_scenario(body.blocks)
    return {
        "status": "loaded",
        "blocks": len(body.blocks),
        "total_duration_s": engine.scenario.total_duration,
    }


@app.delete("/api/sim/scenario")
async def clear_scenario():
    """Clear active scenario, revert to default ride cycle."""
    engine.clear_scenario()
    return {"status": "cleared"}


@app.get("/api/sim/scenario/status")
async def scenario_status():
    """Get current scenario progress."""
    return engine.scenario.get_status()


# =====================================================================
# Document API (read/write markdown)
# =====================================================================

@app.get("/api/docs")
async def list_docs():
    """List all markdown documents."""
    if not DOCS_DIR.exists():
        return {"docs": []}

    docs = []
    for f in sorted(DOCS_DIR.glob("*.md")):
        docs.append({
            "filename": f.name,
            "size_bytes": f.stat().st_size,
            "title": _extract_title(f),
        })
    return {"docs": docs}


@app.get("/api/docs/{filename}")
async def get_doc(filename: str):
    """Get markdown content of a document."""
    filepath = DOCS_DIR / filename
    if not filepath.exists():
        raise HTTPException(404, f"Document not found: {filename}")

    content = filepath.read_text(encoding="utf-8")
    return {"filename": filename, "content": content}


class DocUpdate(BaseModel):
    content: str


@app.put("/api/docs/{filename}")
async def save_doc(filename: str, body: DocUpdate):
    """Save edited markdown content back to disk."""
    filepath = DOCS_DIR / filename
    if not filepath.exists():
        raise HTTPException(404, f"Document not found: {filename}")

    filepath.write_text(body.content, encoding="utf-8")
    logger.info(f"Saved doc: {filename} ({len(body.content)} bytes)")
    return {"status": "saved", "filename": filename}


# =====================================================================
# Source Code API (read-only browsing)
# =====================================================================

@app.get("/api/source")
async def list_source():
    """List all Python source files."""
    files = []
    for f in sorted(SRC_DIR.rglob("*.py")):
        rel = f.relative_to(SRC_DIR)
        files.append({
            "path": str(rel).replace("\\", "/"),
            "size_bytes": f.stat().st_size,
        })
    return {"files": files}


@app.get("/api/source/{filepath:path}")
async def get_source(filepath: str):
    """Get source code content."""
    full = SRC_DIR / filepath
    if not full.exists():
        raise HTTPException(404, f"File not found: {filepath}")

    content = full.read_text(encoding="utf-8")
    return {"path": filepath, "content": content, "lines": content.count("\n") + 1}


# =====================================================================
# Config API
# =====================================================================

@app.get("/api/config")
async def get_config():
    """Get scooter_config.yaml content."""
    cfg_file = CONFIG_DIR / "scooter_config.yaml"
    if not cfg_file.exists():
        raise HTTPException(404, "Config file not found")
    content = cfg_file.read_text(encoding="utf-8")
    return {"content": content}


@app.put("/api/config")
async def save_config(body: DocUpdate):
    """Save config edits back to disk."""
    cfg_file = CONFIG_DIR / "scooter_config.yaml"
    cfg_file.write_text(body.content, encoding="utf-8")
    logger.info(f"Saved config ({len(body.content)} bytes)")
    return {"status": "saved"}


# =====================================================================
# WebSocket — Real-time Telemetry Stream
# =====================================================================

@app.websocket("/ws/telemetry")
async def telemetry_ws(websocket: WebSocket):
    """Stream simulation telemetry at 10 Hz."""
    await websocket.accept()
    logger.info("WebSocket client connected")

    try:
        while True:
            snapshot = engine.get_snapshot()
            await websocket.send_json(snapshot)
            await asyncio.sleep(0.1)  # 10 Hz
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")


# =====================================================================
# README / Project Info API
# =====================================================================

@app.get("/api/readme")
async def get_readme():
    """Get project README."""
    readme = PROJECT_ROOT / "README.md"
    if not readme.exists():
        return {"content": "# SDES\nNo README found."}
    return {"content": readme.read_text(encoding="utf-8")}


# =====================================================================
# Helpers
# =====================================================================

def _extract_title(filepath: Path) -> str:
    """Extract the first heading from a markdown file."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("# "):
                    return line[2:].strip()
        return filepath.stem
    except Exception:
        return filepath.stem


# =====================================================================
# Main
# =====================================================================

if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("  SDES Simulation IDE")
    print(f"  Open: http://localhost:8000")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
