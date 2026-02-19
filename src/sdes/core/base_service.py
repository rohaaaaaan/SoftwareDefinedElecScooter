"""
SDES Base Service — Abstract base class for all vehicle services
=================================================================
Every SDES service (BMS, Motor, Steering, etc.) inherits from this class.
It provides the common lifecycle: init → connect → run → shutdown.

This pattern ensures:
- Consistent logging across all services
- Automatic message bus connection
- Config loading
- Graceful shutdown handling (SIGTERM from systemd)
- Health heartbeat publishing (for VCU watchdog)

Ref: REQ-VCU-002 (Service health monitoring)
"""

import signal
import logging
import time
from abc import ABC, abstractmethod

from sdes.core.config import ScooterConfig, load_config
from sdes.core.message_bus import ServiceNode


class BaseService(ABC):
    """Abstract base class for all SDES services.
    
    Subclasses must implement:
        - setup()      : Initialize service-specific state
        - tick()       : Called every loop iteration (simulation update)
        - on_shutdown(): Cleanup before exit
    
    Optionally override:
        - register_subscriptions(): Subscribe to topics and register callbacks
    
    Usage:
        class BMSService(BaseService):
            def setup(self):
                self.soc = self.config.simulation.initial_soc
            
            def tick(self):
                self.node.publish("battery/status", {"soc": self.soc})
            
            def on_shutdown(self):
                pass
        
        if __name__ == "__main__":
            BMSService("sdes-bms").run()
    """

    def __init__(self, service_name: str, config_path: str | None = None):
        self.service_name = service_name
        self.config: ScooterConfig = load_config(config_path)
        self.node: ServiceNode | None = None
        self._running = False
        self._tick_interval: float = 1.0 / self.config.simulation.tick_rate_hz

        # Set up logging
        logging.basicConfig(
            level=logging.INFO,
            format=f"%(asctime)s [{service_name}] %(levelname)s: %(message)s",
            datefmt="%H:%M:%S",
        )
        self.logger = logging.getLogger(service_name)

        # Register signal handlers for graceful shutdown (systemd sends SIGTERM)
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)

    def _handle_signal(self, signum, frame):
        """Handle shutdown signals gracefully."""
        sig_name = signal.Signals(signum).name
        self.logger.info(f"Received {sig_name}, shutting down...")
        self._running = False

    def run(self):
        """Main entry point — runs the service lifecycle."""
        self.logger.info(f"{'='*60}")
        self.logger.info(f"  SDES Service: {self.service_name}")
        self.logger.info(f"  Vehicle: {self.config.vehicle.name}")
        self.logger.info(f"  Region: {self.config.vehicle.region}")
        self.logger.info(f"  Simulation: {'ON' if self.config.simulation.enabled else 'OFF'}")
        self.logger.info(f"{'='*60}")

        # 1. Connect to message bus
        self.node = ServiceNode(
            service_name=self.service_name,
            host=self.config.message_bus.host,
            pub_port=self.config.message_bus.pub_port,
            sub_port=self.config.message_bus.sub_port,
        )
        self.node.connect()

        # 2. Service-specific setup
        self.setup()
        self.register_subscriptions()

        # 3. Announce service is alive
        self.node.publish("service/health", {
            "service": self.service_name,
            "status": "RUNNING",
            "config_loaded": True,
        })
        self.logger.info("Service ready. Entering main loop.")

        # 4. Main loop
        self._running = True
        self._last_heartbeat = time.time()
        tick_count = 0

        try:
            while self._running:
                loop_start = time.time()

                # Process incoming messages (non-blocking)
                msg = self.node.subscriber.receive(timeout_ms=1)
                if msg:
                    # Dispatch to callbacks
                    for topic_prefix, callbacks in self.node.subscriber._callbacks.items():
                        if msg.topic.startswith(topic_prefix):
                            for cb in callbacks:
                                try:
                                    cb(msg)
                                except Exception as e:
                                    self.logger.error(f"Callback error for {msg.topic}: {e}")

                # Run service tick (simulation update)
                try:
                    self.tick()
                except Exception as e:
                    self.logger.error(f"Tick error: {e}", exc_info=True)

                # Publish heartbeat every 100ms (for VCU watchdog)
                now = time.time()
                if now - self._last_heartbeat >= self.config.message_bus.heartbeat_interval_ms / 1000:
                    self.node.publish("service/health", {
                        "service": self.service_name,
                        "status": "RUNNING",
                        "tick_count": tick_count,
                    })
                    self._last_heartbeat = now

                tick_count += 1

                # Sleep to maintain tick rate
                elapsed = time.time() - loop_start
                sleep_time = self._tick_interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)

        except Exception as e:
            self.logger.critical(f"Fatal error in main loop: {e}", exc_info=True)
        finally:
            # 5. Graceful shutdown
            self.logger.info("Shutting down...")
            self.node.publish("service/health", {
                "service": self.service_name,
                "status": "STOPPING",
            })
            self.on_shutdown()
            self.node.close()
            self.logger.info("Service stopped.")

    @abstractmethod
    def setup(self):
        """Initialize service-specific state.
        
        Called once before the main loop starts.
        The config and node are already available.
        """
        ...

    def register_subscriptions(self):
        """Register message subscriptions and callbacks.
        
        Override this to subscribe to topics:
            self.node.on_message("motor/command", self.handle_motor_cmd)
        """
        pass

    @abstractmethod
    def tick(self):
        """Called every loop iteration.
        
        This is where the service does its work:
        - Update simulation state
        - Read sensors (real hardware)
        - Publish telemetry
        """
        ...

    @abstractmethod
    def on_shutdown(self):
        """Cleanup before service exit.
        
        Called during graceful shutdown (SIGTERM or KeyboardInterrupt).
        """
        ...
