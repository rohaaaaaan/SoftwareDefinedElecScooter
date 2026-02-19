"""
SDES Simulation Engine
========================
Runs the real Python services in background threads with an in-memory
message bus, collects telemetry, and exposes it to WebSocket clients.

Fixes for Windows: patches signal.signal() to be a no-op in child
threads, since Windows only allows signal handlers in the main thread.
"""

import time
import json
import signal
import logging
import threading
import importlib
from typing import Optional

from sdes.core.config import ScooterConfig, load_config
from sdes.core.message_bus import MessageBusProxy, ServiceNode, Message
from simulation.scenario_profiles import ScenarioManager

logger = logging.getLogger("sdes.sim_engine")


def _safe_signal_handler(signum, handler):
    """No-op signal handler that silently ignores registration in threads."""
    pass


class SimulationEngine:
    """Runs SDES services in-process and streams telemetry."""

    def __init__(self, config: Optional[ScooterConfig] = None):
        self.config = config or load_config()
        self.proxy: Optional[MessageBusProxy] = None
        self.service_threads: dict[str, threading.Thread] = {}
        self.monitor_node: Optional[ServiceNode] = None
        self._monitor_thread: Optional[threading.Thread] = None

        # State
        self.running = False
        self.paused = False
        self.speed_multiplier = 1.0
        self.start_time = 0.0

        # Latest telemetry snapshot (threadsafe via lock)
        self._telemetry: dict[str, dict] = {}
        self._lock = threading.Lock()

        # Scenario management
        self.scenario = ScenarioManager()
        self._scenario_thread: Optional[threading.Thread] = None
        self.scenario_overrides: Optional[dict] = None
        self._scenario_lock = threading.Lock()

    def start(self):
        """Start the message bus proxy and all services."""
        if self.running:
            logger.info("Simulation already running")
            return

        logger.info("=" * 60)
        logger.info("  Starting SDES Simulation Engine")
        logger.info("=" * 60)

        # 1. Start message bus proxy
        self.proxy = MessageBusProxy(
            frontend_port=self.config.message_bus.pub_port,
            backend_port=self.config.message_bus.sub_port,
        )
        self.proxy.start()
        time.sleep(0.5)  # Let the proxy bind sockets
        logger.info("  ✓ Message bus proxy started")

        # 2. Start telemetry monitor node
        self.monitor_node = ServiceNode(
            service_name="sim-monitor",
            pub_port=self.config.message_bus.pub_port,
            sub_port=self.config.message_bus.sub_port,
        )
        self.monitor_node.connect()
        self.monitor_node.subscriber.subscribe("")  # Subscribe to ALL topics
        time.sleep(0.3)
        logger.info("  ✓ Telemetry monitor connected")

        # Start monitor thread
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop, daemon=True, name="sim-monitor"
        )
        self._monitor_thread.start()

        # 3. Start each service in its own thread
        self._start_services()

        # 4. Start scenario evaluation thread
        self._scenario_thread = threading.Thread(
            target=self._scenario_loop, daemon=True, name="scenario-eval"
        )
        self._scenario_thread.start()

        self.running = True
        self.start_time = time.time()
        
        # If a scenario was loaded while stopped, start it now
        if self.scenario.blocks:
            logger.info("  ✓ Auto-starting pending scenario")
            self.scenario.start(0.0)

        logger.info("=" * 60)
        logger.info(f"  Simulation RUNNING — {len(self.service_threads)} services")
        logger.info("=" * 60)

    def _start_services(self):
        """Import and start each service in a background thread."""
        service_classes = [
            ("sdes-bms",        "sdes.services.bms_service",        "BMSService"),
            ("sdes-motor",      "sdes.services.motor_service",      "MotorService"),
            ("sdes-steering",   "sdes.services.steering_service",   "SteeringService"),
            ("sdes-brake",      "sdes.services.brake_service",      "BrakeService"),
            ("sdes-tyre",       "sdes.services.tyre_service",       "TyreService"),
            ("sdes-suspension", "sdes.services.suspension_service", "SuspensionService"),
            ("sdes-vcu",        "sdes.services.vcu_service",        "VCUService"),
        ]

        for name, module_path, class_name in service_classes:
            try:
                module = importlib.import_module(module_path)
                cls = getattr(module, class_name)

                def run_service(svc_cls=cls, svc_name=name):
                    """Run a service in a thread, patching signal for Windows."""
                    # Patch signal.signal to no-op (can't register in threads)
                    original_signal = signal.signal
                    signal.signal = _safe_signal_handler

                    try:
                        svc = svc_cls(svc_name)
                        signal.signal = original_signal  # Restore after __init__
                        svc.run()
                    except Exception as e:
                        logger.error(f"Service {svc_name} crashed: {e}", exc_info=True)
                    finally:
                        signal.signal = original_signal

                thread = threading.Thread(target=run_service, daemon=True, name=name)
                thread.start()
                self.service_threads[name] = thread
                logger.info(f"  ✓ Started {name}")
                time.sleep(0.15)  # Stagger starts to avoid port collisions

            except Exception as e:
                logger.error(f"  ✗ Failed to start {name}: {e}", exc_info=True)

    def _monitor_loop(self):
        """Continuously read messages from the bus and update telemetry."""
        logger.info("  ✓ Monitor loop started — listening for telemetry")
        while True:
            try:
                msg = self.monitor_node.subscriber.receive(timeout_ms=100)
                if msg:
                    with self._lock:
                        self._telemetry[msg.topic] = {
                            "topic": msg.topic,
                            "source": msg.source,
                            "timestamp": msg.timestamp,
                            "data": msg.data,
                        }
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                break

    def _scenario_loop(self):
        """Evaluate the active scenario at 50 Hz and publish overrides."""
        logger.info("  ✓ Scenario evaluation thread started")
        while True:
            try:
                if self.running and self.scenario.active:
                    sim_time = time.time() - self.start_time

                    # Gather feedback from telemetry
                    feedback = self._get_scenario_feedback()

                    result = self.scenario.evaluate(sim_time, feedback)
                    with self._scenario_lock:
                        self.scenario_overrides = result

                    # Publish overrides to the message bus so SteeringService can read them
                    if result and self.monitor_node:
                        try:
                            self.monitor_node.publish(
                                topic="scenario/override",
                                data=result,
                            )
                        except Exception:
                            pass
                else:
                    with self._scenario_lock:
                        self.scenario_overrides = None

                time.sleep(0.02)  # 50 Hz
            except Exception as e:
                logger.error(f"Scenario eval error: {e}")
                time.sleep(0.1)

    def _get_scenario_feedback(self) -> dict:
        """Extract current speed and other telemetry for PID profiles."""
        with self._lock:
            motor = self._telemetry.get("motor/telemetry", {}).get("data", {})
            ipc = self._telemetry.get("ipc/display", {}).get("data", {})
            batt = self._telemetry.get("battery/status", {}).get("data", {})

        return {
            "speed_kmh": ipc.get("speed_kmh", motor.get("speed_kmh", 0)),
            "soc": batt.get("soc", 0),
            "rpm": motor.get("rpm", 0),
        }

    def load_scenario(self, block_dicts: list[dict]):
        """Load a scenario from the API."""
        self.scenario.load(block_dicts)
        
        if not self.running:
            logger.info("Starting simulation for loaded scenario")
            self.start()
        else:
            self.scenario.start(time.time() - self.start_time)

    def clear_scenario(self):
        """Clear the active scenario."""
        self.scenario.clear()
        with self._scenario_lock:
            self.scenario_overrides = None

    def get_snapshot(self) -> dict:
        """Get the latest telemetry snapshot for WebSocket clients."""
        with self._lock:
            snapshot = {
                "simulation": {
                    "running": self.running,
                    "paused": self.paused,
                    "speed": self.speed_multiplier,
                    "elapsed_s": time.time() - self.start_time if self.running else 0,
                    "services_active": sum(
                        1 for t in self.service_threads.values() if t.is_alive()
                    ),
                    "services_total": len(self.service_threads),
                    "topics_active": len(self._telemetry),
                },
                "telemetry": dict(self._telemetry),
                "scenario": self.scenario.get_status(),
            }
        return snapshot

    def stop(self):
        """Stop all services and the proxy."""
        logger.info("Stopping simulation engine...")
        self.running = False

        if self.monitor_node:
            try:
                self.monitor_node.close()
            except Exception:
                pass

        if self.proxy:
            try:
                self.proxy.stop()
            except Exception:
                pass

        self.service_threads.clear()
        self._telemetry.clear()
        logger.info("Simulation stopped.")
