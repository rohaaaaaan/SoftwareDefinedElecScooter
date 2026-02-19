"""
SDES Telemetry Service — Structured Data Logger
==================================================
Subscribes to configured ZeroMQ topics and writes structured
JSON-lines log files to disk with automatic file rotation.

This service is essential for:
- Post-ride analysis and diagnostics
- Fleet management data collection
- Safety event recording (DTC history)
- Performance monitoring and optimization

Configuration: config/scooter_config.yaml → telemetry section
Ref: REQ-VCU-006 (Telemetry logging with rotation)
"""

import os
import json
import time
import logging
from pathlib import Path
from datetime import datetime

from sdes.core.base_service import BaseService
from sdes.core.message_bus import Message

logger = logging.getLogger("sdes-telemetry")


# =============================================================================
# Telemetry Service
# =============================================================================

class TelemetryService(BaseService):
    """Data logging service — records vehicle telemetry to disk.

    Features:
    - Subscribes to configurable topics from scooter_config.yaml
    - Writes JSON-lines format (one JSON object per line)
    - Automatic file rotation at configurable size limit
    - Session-based filenames (timestamp at service start)
    - Graceful shutdown with final log flush
    """

    def setup(self):
        """Initialize log directory, open first log file."""
        self._log_dir = Path(self.config.telemetry.log_directory)
        self._max_file_bytes = self.config.telemetry.max_file_size_mb * 1024 * 1024
        self._log_format = self.config.telemetry.log_format
        self._topics = self.config.telemetry.log_topics

        # Create log directory if it doesn't exist
        self._log_dir.mkdir(parents=True, exist_ok=True)

        # Session ID for filenames
        self._session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._file_index = 0
        self._current_file = None
        self._bytes_written = 0
        self._messages_logged = 0

        # Open initial log file
        self._open_new_file()

        # Stats tracking
        self._last_stats_time = time.time()
        self._stats_interval_s = 30  # Log stats every 30 seconds

        self.logger.info(
            f"Telemetry logging to: {self._log_dir} "
            f"(format={self._log_format}, "
            f"max_size={self.config.telemetry.max_file_size_mb}MB, "
            f"topics={len(self._topics)})"
        )

    def register_subscriptions(self):
        """Subscribe to all configured telemetry topics."""
        for topic in self._topics:
            self.node.subscriber.subscribe(topic)
            self.logger.info(f"  📊 Logging topic: {topic}")

        # Also log the callback dispatcher
        self.node.subscriber.on_message("", self._on_any_message)

    def _on_any_message(self, msg: Message):
        """Handle any incoming message — write to log file."""
        # Only log messages from subscribed topics
        if not any(msg.topic.startswith(t) for t in self._topics):
            return

        self._write_log_entry(msg)

    def _write_log_entry(self, msg: Message):
        """Write a single log entry to the current file."""
        if self._current_file is None:
            return

        if self._log_format == "json":
            entry = {
                "ts": msg.timestamp,
                "topic": msg.topic,
                "source": msg.source,
                "data": msg.data,
            }
            line = json.dumps(entry, separators=(",", ":")) + "\n"
        else:
            # CSV fallback — flatten data
            flat_data = ";".join(f"{k}={v}" for k, v in msg.data.items())
            line = f"{msg.timestamp},{msg.topic},{msg.source},{flat_data}\n"

        encoded = line.encode("utf-8")
        self._current_file.write(encoded)
        self._bytes_written += len(encoded)
        self._messages_logged += 1

        # Check if rotation is needed
        if self._bytes_written >= self._max_file_bytes:
            self._rotate_file()

    def _open_new_file(self):
        """Open a new log file with session-based naming."""
        if self._current_file is not None:
            self._current_file.close()

        filename = f"sdes_telemetry_{self._session_id}_{self._file_index:04d}"
        ext = ".jsonl" if self._log_format == "json" else ".csv"
        filepath = self._log_dir / (filename + ext)

        self._current_file = open(filepath, "wb")
        self._bytes_written = 0
        self._file_index += 1

        self.logger.info(f"Opened log file: {filepath.name}")

        # Write CSV header if needed
        if self._log_format == "csv":
            header = b"timestamp,topic,source,data\n"
            self._current_file.write(header)
            self._bytes_written += len(header)

    def _rotate_file(self):
        """Rotate to a new log file when size limit is reached."""
        self.logger.info(
            f"Rotating log file (wrote {self._bytes_written / 1024 / 1024:.1f}MB, "
            f"{self._messages_logged} messages)"
        )
        self._open_new_file()

    def tick(self):
        """Periodic maintenance — flush buffer and log stats."""
        # Flush to disk periodically
        if self._current_file is not None:
            self._current_file.flush()

        # Log stats periodically
        now = time.time()
        if now - self._last_stats_time >= self._stats_interval_s:
            self.logger.info(
                f"📊 Telemetry stats: {self._messages_logged} messages logged, "
                f"{self._bytes_written / 1024:.1f}KB in current file, "
                f"file #{self._file_index}"
            )
            self._last_stats_time = now

    def on_shutdown(self):
        """Flush and close the log file cleanly."""
        if self._current_file is not None:
            self._current_file.flush()
            self._current_file.close()
            self._current_file = None
            self.logger.info(
                f"Telemetry shutdown: {self._messages_logged} total messages logged "
                f"across {self._file_index} file(s)"
            )


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """Entry point for sdes-telemetry command."""
    TelemetryService("sdes-telemetry").run()


if __name__ == "__main__":
    main()
