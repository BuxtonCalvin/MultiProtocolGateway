# Description: Bridge module for InfluxDB v1 output transport with persistent disk backlog and connection monitoring
# File: influxdb_out.py
# forked from influxdb_out.py in the original PythonProtocolGateway repository by Jared Mauch
#
# Copyright 2026 Kevin Burke
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://apache.org
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Bridge module for InfluxDB v1 output transport with persistent disk backlog and connection monitoring
from __future__ import annotations

import importlib.metadata
import logging
import math
import pickle
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Optional, cast
from zoneinfo import ZoneInfo

#  influx db methods are not recognized by type checker
from influxdb import InfluxDBClient  # type: ignore
from influxdb.client import quote_ident  # type: ignore
from influxdb.exceptions import InfluxDBClientError  # type: ignore
from influxdb.resultset import ResultSet  # type: ignore
from tzlocal import get_localzone_name

from classes.protocol_settings import registry_map_entry
from defs.common import TransportSettings, strtobool

from ..protocol_settings import Data_Type, Registry_Type
from .transport_base import (
    BridgeHealthSnapshot,
    BridgeVersionRow,
    DataPayload,
    StaleRegistryState,
    StorageOverview,
    transport_base,
)

# Type alias for a serializable InfluxDB point dict (including the optional
# internal '_backlog_time' sentinel used for age-based eviction)
InfluxPoint = dict[str, object]

# InfluxDB reports the conflict inside a JSON error body, and str(InfluxDBClientError) is that raw body, so the quotes
# around the field and measurement names arrive backslash-escaped (input field \"serial_number\" ...). The optional
# backslashes let this match both the escaped form seen on the wire and the plain form.
_FIELD_CONFLICT_RE: re.Pattern[str] = re.compile(
    r'field type conflict:\s*input field \\?"([^"\\]+)\\?" on measurement \\?"([^"\\]+)\\?" '
    r'is type \w+, already exists as type (\w+)'
)

# Most points sent in one write request when draining the backlog. A backlog can hold thousands of wide points, and
# InfluxDB answers a request body over its max-body-size limit (25 MB by default) with HTTP 413.
_BACKLOG_FLUSH_CHUNK_SIZE: int = 100

# Upper bound on learn-and-retry rounds for one write. InfluxDB names only one conflicting field per rejected request,
# so a point with several conflicting fields needs one round per field.
_MAX_CONFLICT_RETRIES: int = 25

# HTTP 4xx codes that describe the server or the credentials rather than the data, so the points are kept and retried.
_RETRYABLE_CLIENT_ERROR_CODES: frozenset[int] = frozenset({401, 403, 404, 408, 429})


class _WriteOutcome(Enum):
    """What happened to one group of points handed to InfluxDB."""

    WRITTEN = "written"          # the server accepted the points
    REJECTED = "rejected"        # the server refused the points for a data reason; retrying cannot help
    UNAVAILABLE = "unavailable"  # the server could not be reached or could not take the write right now; keep the points

class InfluxDBLogAliaser(logging.Filter):
    def filter(self, record: logging.LogRecord) -> Literal[True]:
        # Check if a log comes from urllib3: not used for anything else in this class.
        # Change the urllib3 name to make log entries legible to users.
        if record.name == "urllib3.connectionpool" or "urllib3.connectionpool" in record.getMessage():
            record.name = "influxdb.connectionpool"
        return True  # let the log pass through

# Get the existing urllib3 logger
urllib_logger: logging.Logger = logging.getLogger("urllib3.connectionpool")

# Attach the filter to it
urllib_logger.addFilter(InfluxDBLogAliaser())


class influxdb_out(transport_base):

    transport_type = "bridge"
    """InfluxDB v1 output transport that writes solar metrics to an InfluxDB server."""

    # ------------------------------------------------------------------
    # Class-level attribute declarations (overridden in __init__)
    # ------------------------------------------------------------------
    host: str = "localhost"
    port: int = 8086
    database: str = "solar"
    username: str = ""
    password: str = ""
    measurement: str = "device_data"
    include_timestamp: bool = True
    include_device_info: bool = True
    batch_size: int = 100
    batch_timeout: float = 10.0
    force_float: bool = True  # Force all numeric fields to floats to avoid type conflicts
    # Timestamp settings
    use_utc_timestamp: bool = False

    # Connection monitoring settings
    reconnect_attempts: int = 5
    reconnect_delay: float = 5.0
    connection_timeout: int = 10

    # Stale data detection settings
    stale_data_timeout: int = 300       # seconds before data is considered stale
    max_stale_attempts: int = 3         # max reconnect attempts per stale period
    retry_delay_mins: int = 5           # minimum minutes between stale reconnect attempts

    # Exponential backoff settings
    use_exponential_backoff: bool = True
    max_reconnect_delay: float = 300.0  # 5 minutes max delay

    # Persistent storage settings
    enable_persistent_storage: bool = True
    backlog_storage_path: str = "backlogs"  # directory, relative to the project root; same key name as the TimescaleDB bridge
    backlog_file_name: str = ""  # backlog file name without extension; blank keeps the historical influxdb_backlog_<transport>
    persistent_storage_path: str = "backlogs"  # deprecated name of backlog_storage_path, still read when that key is absent
    max_backlog_size: int = 10000  # Maximum number of points to store
    max_backlog_age: int = 86400  # 24 hours in seconds

    # Periodic reconnection settings
    periodic_reconnect_interval: float = 14400.0  # 4 hours in seconds

    # Opt-in: let the Bridge Health panel compare the server version with the newest
    # release published on GitHub (one cached request to api.github.com a day).
    # Off by default -- MPG makes no outside network calls unless asked to.
    check_latest_release: bool = False

    # (version, build) from GET /ping and when to ask again; see _probe_server_info.
    _SERVER_INFO_TTL: float = 300.0
    _SERVER_INFO_FAILURE_TTL: float = 30.0

    # Optional local filesystem path to InfluxDB's own data directory (e.g.
    # "/var/lib/influxdb/data"), used only to report on-disk size in the
    # Storage Overview panel. Empty by default — MPG and InfluxDB are very
    # often on different hosts, so this is opt-in, not assumed.
    data_dir: str = ""

    # Runtime state — typed explicitly so mypy / pyright can track them
    client: Optional[InfluxDBClient] = None
    last_batch_time: float = 0.0
    last_connection_check: float = 0.0
    connection_check_interval: float = 300.0  # seconds
    last_periodic_reconnect_attempt: float = 0.0

    # Persistent storage runtime state
    backlog_file: Optional[Path] = None
    _closed: bool = False  # set by close(); makes close()/cleanup()/__del__ idempotent
    backlog_points: list[InfluxPoint]

    def __init__(self, settings: TransportSettings) -> None:

        super().__init__(settings)

        self.host = settings.get("host", fallback=self.host)
        self.port = settings.getint("port", fallback=self.port)
        self.database = settings.get("database", fallback=self.database)
        self.username = settings.get("username", fallback=self.username)
        self.password = settings.get("password", fallback=self.password)
        self.measurement = settings.get("measurement", fallback=self.measurement)
        self.include_timestamp = strtobool(settings.get("include_timestamp", fallback=self.include_timestamp))
        self.include_device_info = strtobool(settings.get("include_device_info", fallback=self.include_device_info))
        self.batch_size = settings.getint("batch_size", fallback=self.batch_size)
        self.batch_timeout = settings.getfloat("batch_timeout", fallback=self.batch_timeout)
        self.force_float = strtobool(settings.get("force_float", fallback=self.force_float))
        self.check_latest_release = strtobool(settings.get("check_latest_release", fallback=self.check_latest_release))
        self._server_info_cache: tuple[tuple[str | None, str | None], float] | None = None

        # Connection monitoring settings
        self.reconnect_attempts = settings.getint("reconnect_attempts", fallback=self.reconnect_attempts)
        self.reconnect_delay = settings.getfloat("reconnect_delay", fallback=self.reconnect_delay)
        self.connection_timeout = settings.getint("connection_timeout", fallback=self.connection_timeout)

        # Stale data detection settings
        self.stale_data_timeout: int = settings.getint("stale_data_timeout", fallback=self.stale_data_timeout)
        self.max_stale_attempts: int = settings.getint("max_stale_attempts", fallback=self.max_stale_attempts)
        self.retry_delay_mins: int = settings.getint("retry_delay_mins", fallback=self.retry_delay_mins)

        # Stale data runtime state — keyed by transport_name, tracks last seen data and timestamps for stale detection logic
        self._stale_registry: dict[str, StaleRegistryState] = {}

        # Timestamp timezone setting — mirrors timescaledb.use_utc_timestamp. This never changes what InfluxDB stores (points
        # are written as epoch nanoseconds, which carry no timezone); it only picks the zone this bridge uses to show and to
        # accept times in the web UI's metric editor.
        self.use_utc_timestamp: bool = strtobool(settings.get("use_utc_timestamp", fallback=str(self.use_utc_timestamp)))
        self.machine_timezone: str = "UTC" if self.use_utc_timestamp else get_localzone_name()
        self._log.info(f"InfluxDB timestamp timezone: {self.machine_timezone}")

        # Upstream reconnect callback — wired by protocol_gateway via _wire_reconnect_hooks,
        self.request_upstream_reconnect: Callable[[str], None] | None = None

        # Exponential backoff settings
        self.use_exponential_backoff = strtobool(settings.get("use_exponential_backoff", fallback=self.use_exponential_backoff))
        self.max_reconnect_delay = settings.getfloat("max_reconnect_delay", fallback=self.max_reconnect_delay)

        # Persistent storage settings
        self.enable_persistent_storage = strtobool(settings.get("enable_persistent_storage", fallback=self.enable_persistent_storage))
        # backlog_storage_path is the current name (shared with the TimescaleDB bridge); persistent_storage_path is the
        # older one and is still honored so existing config files keep working.
        self.persistent_storage_path = settings.get("persistent_storage_path", fallback=self.persistent_storage_path)
        self.backlog_storage_path = settings.get("backlog_storage_path", fallback=self.persistent_storage_path)
        self.backlog_file_name = settings.get("backlog_file_name", fallback=self.backlog_file_name)
        self.max_backlog_size = settings.getint("max_backlog_size", fallback=self.max_backlog_size)
        self.max_backlog_age = settings.getint("max_backlog_age", fallback=self.max_backlog_age)

        # Periodic reconnection settings
        self.periodic_reconnect_interval = settings.getfloat("periodic_reconnect_interval", fallback=self.periodic_reconnect_interval)

        # Optional local filesystem path to InfluxDB's own data directory,
        # for the Storage Overview panel's on-disk size figure. Left blank
        # unless explicitly configured — see class-level comment above.
        self.data_dir = settings.get("data_dir", fallback=self.data_dir)


        # Instance-level mutable state
        self.batch_points: list[InfluxPoint] = []
        self.backlog_points: list[InfluxPoint] = []
        self._batch_lock: threading.Lock = threading.Lock()

        self._measurement_field_types: dict[str, dict[str, str]] = {}

        if self.enable_persistent_storage:
            self._init_persistent_storage()

    # ------------------------------------------------------------------
    # Persistent storage helpers
    # ------------------------------------------------------------------

    def _init_persistent_storage(self) -> None:
        """Initialize persistent storage for data backlog."""
        try:
            project_root: Path = Path(__file__).resolve().parents[2]
            # Force path to look relative by stripping leading slashes/drives
            clean_setting: str = self.backlog_storage_path.lstrip("\\/")
            storage_dir: Path = (project_root / clean_setting).resolve()

            storage_dir.mkdir(parents=True, exist_ok=True)

            self.backlog_file = self._resolve_backlog_file(storage_dir)

            self._load_backlog()

            self._log.info(f"Persistent storage initialized: {self.backlog_file}")
            self._log.info(f"Loaded {len(self.backlog_points)} points from backlog")

        except Exception as e:
            self._log.error(f"Failed to initialize persistent storage: {e}")
            self.enable_persistent_storage = False
            self.send_message(
                message="Error: Failed to initialize persistent storage for InfluxDB backlog. Check logs for details.",
                title="MPG InfluxDB Backlog Initialization Error",
                priority=1
            )

    def _resolve_backlog_file(self, storage_dir: Path) -> Path:
        """Return the backlog file path inside ``storage_dir``, honoring ``backlog_file_name``.

        With no ``backlog_file_name`` the historical ``influxdb_backlog_<transport name>.pkl`` is used. With one, the file is
        ``<backlog_file_name>.pkl`` (only the final path component of the setting is used, so it cannot leave ``storage_dir``).
        When the configured file does not exist yet but the historical one does, the historical file is renamed so that
        points already waiting in it are not abandoned by the new name.
        """
        legacy_file: Path = storage_dir / f"influxdb_backlog_{self.transport_name}.pkl"
        configured: str = Path(self.backlog_file_name.strip()).name
        if not configured:
            return legacy_file
        if configured.endswith(".pkl"):
            configured = configured[: -len(".pkl")]
        backlog_file: Path = storage_dir / f"{configured}.pkl"
        if not backlog_file.exists() and legacy_file.exists() and legacy_file != backlog_file:
            legacy_file.rename(backlog_file)
            msg: str = f"Renamed existing backlog file {legacy_file.name} to {backlog_file.name} to match backlog_file_name"
            self._log.info(msg)
        return backlog_file

    def _load_backlog(self) -> None:
        """Load backlog points from persistent storage."""
        if self.backlog_file is None or not self.backlog_file.exists():
            self.backlog_points = []
            return

        try:
            self.backlog_points = pickle.loads(self.backlog_file.read_bytes())  # noqa: S301

            # Remove points older than max_backlog_age
            current_time: float = time.time()
            original_count: int = len(self.backlog_points)
            self.backlog_points = [
                point for point in self.backlog_points
                if current_time - cast(float, point.get("_backlog_time", 0.0)) < self.max_backlog_age
            ]

            if len(self.backlog_points) < original_count:
                self._log.info(f"Cleaned {original_count - len(self.backlog_points)} old points from backlog")
                self._save_backlog()

        except Exception as e:
            self._log.error(f"Failed to load backlog: {e}")
            self.backlog_points = []

    def _save_backlog(self) -> None:
        """Save backlog points to persistent storage."""
        if self.backlog_file is None or not self.enable_persistent_storage:
            return

        try:
            self.backlog_file.write_bytes(pickle.dumps(self.backlog_points))
        except Exception as e:
            self._log.error(f"Failed to save backlog: {e}")
            self.send_message(
                message="Error: Failed to save InfluxDB backlog. Check logs for details.",
                title="MPG InfluxDB Backlog Save Error",
                priority=1
            )

    def _add_points_to_backlog(self, points: list[InfluxPoint]) -> None:
        """Append points to the persistent backlog and save the file once.

        Trims the oldest points if the backlog exceeds max_backlog_size.
        _backlog_time is always UTC Unix time regardless of the timezone setting.
        If persistent storage is disabled the points are discarded with a warning.
        """
        if not points:
            return

        if not self.enable_persistent_storage:
            self._log.warning(f"Persistent storage disabled, {len(points)} point(s) will be lost")
            return

        stamp: float = time.time()
        for point in points:
            point["_backlog_time"] = stamp
        self.backlog_points.extend(points)

        overflow: int = len(self.backlog_points) - self.max_backlog_size
        if overflow > 0:
            del self.backlog_points[:overflow]
            self._log.warning(f"Backlog full, removed {overflow} oldest point(s)")

        self._save_backlog()

    def _add_to_backlog(self, point: InfluxPoint) -> None:
        """Add a single point to the persistent backlog."""
        self._add_points_to_backlog([point])

    def _drain_batch_to_backlog(self) -> None:
        """Move (not copy) any pending in-memory batch points into the backlog.

        Used by the offline path so each point lives in exactly one place and
        chronological order is preserved.
        """
        with self._batch_lock:
            pending: list[InfluxPoint] = self.batch_points
            self.batch_points = []
        self._add_points_to_backlog(pending)


    def _flush_backlog(self) -> None:
        """Write the backlog to InfluxDB in chunks, removing each chunk once the server has dealt with it.

        • Chunking: a backlog can hold thousands of wide points. Sending them in one request exceeds InfluxDB's
        maximum request size and the server answers HTTP 413, so the backlog is sent _BACKLOG_FLUSH_CHUNK_SIZE
        points at a time. A chunk the server still reports as too large is split further by _write_points().
        • Clearing existing poisoned points: each chunk runs through _resolve_field_conflicts() and, when InfluxDB
        names a type conflict, _learn_conflict_from_error(), so previously stuck points flush cleanly.
        • Partial progress is kept: chunks that were written (or refused for a data reason that retrying cannot fix)
        leave the backlog; the first chunk that cannot be delivered stops the flush and stays queued for next time.
        • If the backlog is empty or the connection is down, this method does nothing. It never changes
        self.connected: a refused write is a data problem, not a lost connection.
        """
        if not self.backlog_points or not self.connected:
            return

        total: int = len(self.backlog_points)
        start_msg: str = f"Flushing {total} backlog points to InfluxDB in chunks of up to {_BACKLOG_FLUSH_CHUNK_SIZE}"
        self._log.info(start_msg)

        written: int = 0
        rejected: int = 0
        while self.backlog_points:
            chunk: list[InfluxPoint] = [
                {k: v for k, v in point.items() if k != "_backlog_time"}
                for point in self.backlog_points[:_BACKLOG_FLUSH_CHUNK_SIZE]
            ]
            outcome: _WriteOutcome = self._write_points(chunk)
            if outcome is _WriteOutcome.UNAVAILABLE:
                break
            del self.backlog_points[:len(chunk)]
            if outcome is _WriteOutcome.WRITTEN:
                written += len(chunk)
            else:
                rejected += len(chunk)

        if written or rejected:
            self._save_backlog()

        remaining: int = len(self.backlog_points)
        if remaining:
            stop_msg: str = (
                f"InfluxDB backlog flush stopped early: wrote {written}, discarded {rejected}, "
                f"{remaining} point(s) remain queued for the next attempt"
            )
            self._log.warning(stop_msg)
        else:
            done_msg: str = f"Backlog flush complete: wrote {written} point(s), discarded {rejected} rejected point(s)"
            self._log.info(done_msg)


    def _now_ts(self) -> datetime:
        """
        Returns the current timestamp in the configured timezone.
        UTC if use_utc_timestamp = true, otherwise local machine timezone.
        _now_tz() module function scoped to this instance since InfluxDB timestamps are set imperatively.
        """
        if self.use_utc_timestamp:
            return datetime.now(timezone.utc)
        return datetime.now().astimezone()

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    def connect(self) -> bool:
        """Initialize the InfluxDB client connection."""
        self._log.info("influxdb_out connect")
        self._closed = False

        try:
            self.client = InfluxDBClient(
                host=self.host,
                port=self.port,
                username=self.username if self.username else "",
                password=self.password if self.password else "",
                database=self.database,
                timeout=self.connection_timeout,
            )
            self.client.ping()

            # Create database if it doesn't exist
            databases: list[dict[str, str]] = self.client.get_list_database() # type: ignore[reportUnknownMemberType]
            if not any(db["name"] == self.database for db in databases):
                self._log.info(f"Creating InfluxDB database: {self.database}")
                self.client.create_database(self.database) # type: ignore[reportUnknownMemberType]

        except ImportError:
            self._log.error("InfluxDB client not installed. Please install with: pip install influxdb")
            self.connected = False
            return False
        except Exception as e:
            self._log.error(f"Failed to connect to InfluxDB: {e}")
            self.connected = False
            return False
        else:

            self.connected = True
            self.last_connection_check = time.time()
            self.last_periodic_reconnect_attempt = time.time()
            self._log.info(f"Connected to InfluxDB at {self.host}:{self.port}")

            if self.enable_persistent_storage:
                self._flush_backlog()

            return True


    def _check_connection(self) -> bool:
        """Check if the connection is still alive and reconnect if necessary."""
        current_time: float = time.time()

        # Proactive periodic reconnect check
        if (self.periodic_reconnect_interval > 0 and
                current_time - self.last_periodic_reconnect_attempt >= self.periodic_reconnect_interval):

            self.last_periodic_reconnect_attempt = current_time
            self._log.info(f"Periodic InfluxDB reconnection check (every {self.periodic_reconnect_interval} seconds)")

            # Check if active connection exists; if not, immediately attempt reconnect
            if not (self.connected and self.client):
                return self._attempt_reconnect()

            try:
                self.client.ping()
            except Exception as e:
                self._log.warning(f"Periodic InfluxDB connection check failed: {e}")
                return self._attempt_reconnect()

        # Throttle routine checks to avoid excessive pings
        if current_time - self.last_connection_check < self.connection_check_interval:
            return self.connected

        self.last_connection_check = current_time

        if not self.connected or not self.client:
            return self._attempt_reconnect()

        try:
            self.client.ping()
        except Exception as e:
            self._log.warning(f"InfluxDB Connection check failed: {e}")
            return self._attempt_reconnect()
        else:
            return True


    def _attempt_reconnect(self) -> bool:
        """Attempt to reconnect to InfluxDB with exponential backoff."""
        self._log.info(f"Attempting to reconnect to InfluxDB at {self.host}:{self.port}")

        for attempt in range(self.reconnect_attempts):
            try:
                self._log.info(f"InfluxDB Reconnection attempt {attempt + 1}/{self.reconnect_attempts}")

                if self.client:
                    try:
                        self.client.close()
                    except Exception as e:
                        self._log.warning(
                            f"Failed to close existing InfluxDB client during reconnect attempt: {e} "
                            f"{attempt + 1}/{self.reconnect_attempts}"
                        )

                self.client = InfluxDBClient(
                    host=self.host,
                    port=self.port,
                    username=self.username if self.username else "",
                    password=self.password if self.password else "",
                    database=self.database,
                    timeout=self.connection_timeout,
                )
                self.client.ping()

            except Exception as e:
                self._log.warning(f"InfluxDB Reconnection attempt {attempt + 1} failed: {e}")
                if attempt < self.reconnect_attempts - 1:
                    if self.use_exponential_backoff:
                        delay: float = min(self.reconnect_delay * (2 ** attempt), self.max_reconnect_delay)
                        self._log.info(f"Waiting {delay:.1f} seconds before next attempt (exponential backoff)")
                    else:
                        delay = self.reconnect_delay
                        self._log.info(f"Waiting {delay:.1f} seconds before next attempt")
                    time.sleep(delay)
            else:
                # This block runs only if client creation and ping succeed without throwing exceptions
                self.connected = True
                self.last_periodic_reconnect_attempt = time.time()
                self._log.info("Successfully reconnected to InfluxDB")

                if self.enable_persistent_storage:
                    self._flush_backlog()
                    self._log.info("Flushed InfluxDB backlog after successful reconnection")

                return True

        self._log.error(f"Failed to reconnect to InfluxDB after {self.reconnect_attempts} attempts")
        self.connected = False
        return False


    def trigger_periodic_reconnect(self) -> bool:
        """Manually trigger a periodic reconnection check."""
        self.last_periodic_reconnect_attempt = 0.0
        return self._check_connection()

    def get_health_snapshot(self) -> BridgeHealthSnapshot:
        """
        Read-only snapshot of this bridge's live connection/backlog/
        staleness state, for the device page's "Bridge Health" panel.
        Pulls together state that's otherwise scattered across connection
        management, persistent storage, and stale-data detection — nothing
        here is a fresh query, just this instance's own attributes.

        `connected` is included for completeness but isn't necessarily
        rendered by the panel — the device page already shows connection
        status in its own status badge, so the template may choose to
        skip repeating it here.
        """
        stale_count: int = sum(1 for s in self._stale_registry.values() if s.get("is_stale"))

        return {
            "connected": self.connected,
            "batch_pending": len(self.batch_points),
            "batch_size": self.batch_size,
            "backlog_count": len(self.backlog_points),
            "max_backlog_size": self.max_backlog_size,
            "max_backlog_age": self.max_backlog_age,
            "persistent_storage_enabled": self.enable_persistent_storage,
            "periodic_reconnect_interval": self.periodic_reconnect_interval,
            "last_periodic_reconnect_attempt": self.last_periodic_reconnect_attempt,
            "stale_transport_count": stale_count,
            "tracked_transport_count": len(self._stale_registry),
        }

    def _probe_server_info(self) -> tuple[str | None, str | None]:
        """
        (version, build) the InfluxDB 1.x server reports on ``GET /ping`` (the
        ``X-Influxdb-Version`` and ``X-Influxdb-Build`` headers, e.g. ("1.11.7", "OSS")),
        or (None, None) when not connected or the server cannot be reached.

        Uses the bridge's own client, so TLS, credentials and timeout are exactly what
        the connection uses.  Never raises.  Cached for a few minutes (a failure for
        only seconds), so the panel does not cost a request on every page load.
        """
        now: float = time.time()
        cached: tuple[tuple[str | None, str | None], float] | None = self._server_info_cache
        if cached is not None and cached[1] > now:
            return cached[0]

        info: tuple[str | None, str | None] = (None, None)
        client: InfluxDBClient | None = self.client
        if self.connected and client is not None:
            try:
                response: Any = cast(Any, client).request(url="ping", method="GET", expected_response_code=204)
                version: str = str(response.headers.get("X-Influxdb-Version", "")).strip()
                build: str = str(response.headers.get("X-Influxdb-Build", "")).strip()
                info = (version or None, build or None)
            except Exception as exc:  # noqa: BLE001 - informational probe, must never break the panel
                self._log.debug(f"influxdb_out: GET /ping for version info failed: {exc}")

        ttl: float = self._SERVER_INFO_TTL if info[0] else self._SERVER_INFO_FAILURE_TTL
        self._server_info_cache = (info, now + ttl)
        return info

    def get_version_info(self) -> list[BridgeVersionRow]:
        """
        Rows for the "Versions" group of the Bridge Health panel: the InfluxDB server
        (version and build such as OSS or Enterprise, from GET /ping) and the Python
        ``influxdb`` client library MPG talks to it with.
        """
        version, build = self._probe_server_info()
        try:
            client_version: str | None = importlib.metadata.version("influxdb")
        except importlib.metadata.PackageNotFoundError:
            client_version = None
        return [
            {"label": "InfluxDB server", "version": version, "detail": build},
            {"label": "Python client (influxdb)", "version": client_version, "detail": None},
        ]

    def get_storage_overview(self) -> StorageOverview:
        """
        Best-effort, read-only storage snapshot for the device page's
        Storage Overview panel: configured retention policies, discovered
        measurements, and an approximate row count for one sample
        measurement (the first one discovered).

        Only samples one measurement rather than every one — InfluxDB v1
        has no single database-wide row-count function, so counting every
        measurement would mean one COUNT(*) query per measurement, which
        doesn't belong in a page-load info panel.

        COUNT(*) on InfluxDB v1 returns one count per field column (e.g.
        count_vbat, count_soc, ...), not a single row count, since not
        every point necessarily has every field. The highest of those
        per-field counts is used as the representative row estimate.

        data_dir sizing is entirely optional (see the data_dir setting)
        and only attempted if configured AND the path exists on this
        machine's local filesystem — MPG and InfluxDB are very often on
        separate hosts, in which case this is silently skipped rather than
        erroring. Note this does a full recursive stat() walk of the
        directory, which can be slow on a large data set; it only runs
        when this panel is loaded, not on a timer.

        has_table_stats/table_stats/columns/heap_profile are always
        False/empty/None here — InfluxDB v1 has no system.chunks or
        information_schema.columns equivalent, and no Rust pprof debug
        endpoint. They're present in this dict anyway (rather than
        omitted) purely so the shared bridge_influxdb_storage_panel.html template
        can treat v1 and v3 result shapes identically without `is defined`
        guards — see influxdb3_out.get_storage_overview for the v3 side.

        Nothing here raises — a failed query is recorded in `error` and
        the rest of the snapshot still returns.
        """
        result: StorageOverview = {
            "connected": self.connected,
            "database": self.database,
            "items_label": "Measurements",
            "has_table_stats": False,
            "table_stats": [],
            "columns": [],
            "item_names": [],
            "sample_item": None,
            "sample_item_approx_rows": None,
            "retention_policies": [],
            "data_dir": self.data_dir or None,
            "data_dir_size_bytes": None,
            "data_dir_size_display": None,
            "heap_profile": None,
            "v1_diagnostics": {},
            "error": None,
        }

        if not self.connected or self.client is None:
            result["error"] = "Not connected to InfluxDB."
            return result

        errors: list[str] = []

        # 1. Fetch and Format Retention Policies
        try:
            # Drop the inline ignores by assigning the raw query result to a loosely typed variable
            rp_result: Any = self.client.query(f'SHOW RETENTION POLICIES ON "{self.database}"')  # type: ignore

            result["retention_policies"] = [
                {
                    "name": p.get("name"),
                    "duration": p.get("duration"),
                    "shardGroupDuration": p.get("shardGroupDuration"),
                    "default": p.get("default", False)
                }
                for p in rp_result.get_points()
            ]
        except Exception as e:
            self._log.error(f"get_storage_overview: SHOW RETENTION POLICIES failed: {e}")
            errors.append(f"Retention policy query failed: {e}")


        # 2. Extract Specific Stats Safely (Bypassing the global parsing issue)
        v1_diag: dict[str, dict[str, object]] = {}

        # Safely query Runtime stats separately via SHOW STATS
        try:
            runtime_res: Any = self.client.query("SHOW STATS FOR 'runtime'")  # type: ignore
            if runtime_res and hasattr(runtime_res, 'raw') and "series" in runtime_res.raw:
                for series in runtime_res.raw.get("series", []):
                    if "columns" in series and "values" in series and series["values"]:
                        v1_diag["runtime"] = dict(zip(series["columns"], series["values"][0]))
        except Exception as e:
            self._log.warning(f"get_storage_overview: Isolated runtime diagnostics skipped: {e}")

        # Query Engine Database metric tags safely
        try:
            # Do the same here to clean up the tags and database lookups
            stats_res: Any = self.client.query("SHOW STATS FOR 'database'")  # type: ignore
            if stats_res and hasattr(stats_res, 'raw') and "series" in stats_res.raw:
                for series in stats_res.raw.get("series", []):
                    if series.get("tags", {}).get("database") == self.database:
                        if "columns" in series and "values" in series and series["values"]:
                            v1_diag["database"] = dict(zip(series["columns"], series["values"][0]))
        except Exception as e:
            self._log.warning(f"get_storage_overview: Isolated database stats skipped: {e}")


        # Query WAL Engine properties safely
        try:
            engine_res: Any = self.client.query("SHOW STATS FOR 'engine'")  # type: ignore
            if engine_res and hasattr(engine_res, 'raw') and "series" in engine_res.raw:
                for series in engine_res.raw.get("series", []):
                    if series.get("tags", {}).get("database") == self.database:
                        if "columns" in series and "values" in series and series["values"]:
                            v1_diag["engine"] = dict(zip(series["columns"], series["values"][0]))
        except Exception as e:
            self._log.warning(f"get_storage_overview: Isolated engine stats skipped: {e}")

        result["v1_diagnostics"] = v1_diag

        # 3. Fetch Measurements & Fast Row Approximation
        try:
            meas_result: Any = self.client.query(f'SHOW MEASUREMENTS ON "{self.database}"')  # type: ignore
            measurements: list[str] = [p["name"] for p in meas_result.get_points() if "name" in p]
            result["item_names"] = measurements

            if measurements:
                first: str = measurements[0]
                result["sample_item"] = first

                try:
                    count_result: Any = self.client.query( # type: ignore
                        f'SELECT COUNT(*) FROM "{first}" ORDER BY time DESC LIMIT 1',  # noqa: S608
                        database=self.database
                    )
                    points: list[dict] = list(count_result.get_points())  # type: ignore
                    if points:
                        field_counts: list[int | float] = [v for k, v in points[0].items() if k != "time" and isinstance(v, (int, float))] # type: ignore
                        result["sample_item_approx_rows"] = int(max(field_counts)) if field_counts else 0
                except Exception as e:
                    self._log.error(f"get_storage_overview: COUNT(*) failed: {e}")
                    errors.append(f"Row count query failed for '{first}': {e}")
        except Exception as e:
            self._log.error(f"get_storage_overview: SHOW MEASUREMENTS failed: {e}")
            errors.append(f"Measurement discovery failed: {e}")

        # 4. Local File System Sizing
        if self.data_dir:
            try:
                data_path = Path(self.data_dir)
                if data_path.is_dir():
                    total_bytes: int = sum([f.stat().st_size for f in data_path.rglob("*") if f.is_file() and not f.is_symlink()])
                    result["data_dir_size_bytes"] = total_bytes

                    if total_bytes < 1024**2:
                        result["data_dir_size_display"] = f"{total_bytes / 1024:.1f} KB"
                    elif total_bytes < 1024**3:
                        result["data_dir_size_display"] = f"{total_bytes / 1024**2:.1f} MB"
                    else:
                        result["data_dir_size_display"] = f"{total_bytes / 1024**3:.1f} GB"
            except Exception as e:
                self._log.warning(f"get_storage_overview: directory walk failed: {e}")

        if errors:
            result["error"] = " | ".join(errors)

        return result

    # ------------------------------------------------------------------
    # Data writing
    # ------------------------------------------------------------------

    def write_data(self, data: DataPayload, from_transport: transport_base) -> None:
        """Entry point for incoming inverter data. Routes to online or offline path."""
        if data.get("LCDMachineModelCode") and data["LCDMachineModelCode"] != "MPG":
            from_transport.device_model = str(data["LCDMachineModelCode"])

        if self._log.isEnabledFor(logging.DEBUG):
            self._log.debug(
                f"InfluxDB_Out: Received data from {from_transport.transport_name} "
                f"(serial: {from_transport.device_serial_number}) with {len(data)} fields"
            )

        # Stale data detection — runs regardless of connection state so that
        # a stale scraper is detected even while InfluxDB itself is offline.
        transport_id: str = from_transport.transport_name
        timestamp: datetime = self._now_ts()
        is_stale: bool = self._check_is_stale(transport_id, data, timestamp)
        self._commit_transport_state(transport_id, data, timestamp, is_stale)

        if not self._check_connection():
            self._log.warning("Not connected to InfluxDB, storing data in backlog")
            self._process_and_store_data(data, from_transport)
            return

        self._process_and_write_data(data, from_transport)

    def _build_tags(self, from_transport: transport_base) -> dict[str, str]:
        """Return a tag dict populated with device metadata."""
        if not self.include_device_info:
            return {}
        return {
            "device_identifier": from_transport.device_identifier,
            "device_name": from_transport.device_name,
            "device_manufacturer": from_transport.device_manufacturer,
            "device_model": from_transport.device_model,
            "device_serial_number": from_transport.device_serial_number,
            "transport": from_transport.transport_name,
        }

    def _build_fields(self, data: DataPayload, from_transport: transport_base) -> dict[str, int | float | str]:
        """Classify and coerce each data key into the appropriate Python type for InfluxDB."""
        fields: dict[str, int | float | str] = {}

        for key, value in data.items():
            should_force_float: bool = False
            is_enum: bool = False
            is_ascii: bool = False

            if hasattr(from_transport, "protocolSettings") and from_transport.protocolSettings:
                for registry_type in [Registry_Type.INPUT, Registry_Type.HOLDING, Registry_Type.COIL, Registry_Type.DISCRETE]:
                    registry_map: list[registry_map_entry] = from_transport.protocolSettings.get_registry_map(registry_type)
                    for e in registry_map:
                        if e.variable_name.lower() == key.lower():
                            if e.unit_mod != 1.0:
                                should_force_float = True
                            if getattr(e, "has_enum_mapping", False):
                                is_enum = True
                            # pickup code descriptions here.
                            if getattr(e, "data_type", None) == Data_Type.ASCII or getattr(e, 'data_type', None) == Data_Type.STRING:
                                is_ascii = True
                            break
                    if should_force_float or is_enum or is_ascii:
                        break

            if is_enum or is_ascii:
                fields[key] = str(value)
                continue

            try:
                # If it's already a string and contains alpha characters ie synthetic labels or special characters or spaces,
                # we don't want to convert it to a number, so we just keep it as a string and don't log it as a failure

                if isinstance(value, str) and (
                    not value
                    or any(c.isalpha() for c in value)
                    or any(c in value for c in (" ", "_", "-", "."))
                ):
                    fields[key] = value
                    continue


                float_val: float = float(value)
                if self.force_float or should_force_float:
                    fields[key] = float_val
                else:
                    fields[key] = int(float_val) if float_val.is_integer() else float_val
            except (ValueError, TypeError):
                fields[key] = str(value)
                self._log.debug(f"InfluxDB_Out: Field {key}: {value} -> string (conversion failed)")

        return fields

    def _create_influxdb_point(self, data: DataPayload, from_transport: transport_base) -> InfluxPoint:
        """Create an InfluxDB point dict from data and transport metadata."""
        tags: dict[str, str] = self._build_tags(from_transport)
        self._log.debug(f"Tags: {tags}")

        point: InfluxPoint = {
            "measurement": self.measurement,
            "tags": tags,
            "fields": self._build_fields(data, from_transport),
        }

        if self.include_timestamp:
            point["time"] = int(self._now_ts().timestamp() * 1e9)  # nanoseconds

        return point

    def _row_changed(self, state: StaleRegistryState, row: DataPayload) -> bool:
        """
        True if any field in `row` differs from the row the current unchanged period started with.
        Numeric comparisons use math.isclose to avoid false positives from floating point noise.
        """
        for key, val in row.items():
            prev: int | float | str | None = state["last_row"].get(key)
            if isinstance(val, (int, float)) and isinstance(prev, (int, float)):
                if not math.isclose(val, prev, rel_tol=1e-4, abs_tol=1e-6):
                    return True
            elif val != prev:
                return True
        return False

    def _check_is_stale(self, transport_id: str, row: DataPayload, timestamp: datetime) -> bool:
        """
        Returns True if the incoming data payload is identical to the payload that started the
        current unchanged period for this transport, and has been unchanged for longer than
        stale_data_timeout seconds.
        """
        state: StaleRegistryState | None = self._stale_registry.get(transport_id)
        if not state:
            return False

        if self._row_changed(state, row):
            return False

        elapsed: timedelta = timestamp - state["start_ts"]
        return elapsed > timedelta(seconds=self.stale_data_timeout)


    def _commit_transport_state(self, transport_id: str, row: DataPayload, timestamp: datetime, is_stale: bool) -> None:
        """
        Updates the stale registry for this transport after each write_data call.

        - Changed data resets the unchanged-period timer and all counters.
        - Unchanged data that has not yet reached stale_data_timeout leaves the timer running
          (start_ts is only reset when the data actually changes).
        - Stale data calls _handle_stale_event on every write; that method caps reconnect
          requests at max_stale_attempts and spaces them at least retry_delay_mins apart.
        """
        if transport_id not in self._stale_registry:
            self._stale_registry[transport_id] = {
                "last_row": dict(row), "start_ts": timestamp, "is_stale": False,
                "last_seen": timestamp, "stale_event_count": 0, "last_event_ts": None,
            }

        state: StaleRegistryState = self._stale_registry[transport_id]
        state["last_seen"] = timestamp

        self._log.debug(
            f"InfluxDB_Out: Committing state for transport: {transport_id} | "
            f"is_stale: {is_stale} | "
            f"elapsed: {timestamp - state['start_ts']}"
        )

        if self._row_changed(state, row):
            # Fresh data — restart the unchanged period and clear the throttle
            state.update({
                "last_row": dict(row), "start_ts": timestamp,
                "is_stale": False, "stale_event_count": 0,
                "last_event_ts": None,
            })
        elif is_stale:
            state["is_stale"] = True
            elapsed: timedelta = timestamp - state["start_ts"]
            self._handle_stale_event(transport_id, timestamp, elapsed)


    def _handle_stale_event(self, transport_id: str, current_time: datetime, total_stale_elapsed: timedelta) -> None:
        """
        Fires when a transport's data is detected as stale. Triggers an upstream
        reconnect via the gateway callback (if wired) up to max_stale_attempts
        times, with a minimum of retry_delay_mins between attempts.
        Sends a push notification on each attempt.
        """
        state: StaleRegistryState | None = self._stale_registry.get(transport_id)
        if not state:
            return

        # Cap reconnect attempts per stale period
        if state["stale_event_count"] >= self.max_stale_attempts:
            self._log.debug(f"[{transport_id}] InfluxDB_Out: Max stale retry attempts reached. No further reconnects.")
            return

        # Throttle: enforce minimum gap between attempts
        if state["last_event_ts"] is not None:
            time_since_last: timedelta = current_time - state["last_event_ts"]
            if time_since_last < timedelta(minutes=self.retry_delay_mins):
                return

        state["stale_event_count"] += 1
        state["last_event_ts"] = current_time

        # Trigger upstream reconnect via gateway callback
        if self.request_upstream_reconnect:
            try:
                self._log.warning(
                    f"[{transport_id}] InfluxDB_Out: Data stale. Requesting reconnect "
                    f"(Attempt {state['stale_event_count']}/{self.max_stale_attempts})."
                )
                self.request_upstream_reconnect(transport_id)
            except Exception:
                self._log.exception(f"[{transport_id}] InfluxDB_Out: Failed requesting upstream reconnect.")

        # Push notification
        try:
            minutes: float = total_stale_elapsed.total_seconds() / 60
            self.send_message(
                message=(
                    f"InfluxDB_Out: Transport [{transport_id}] stale for {minutes:.1f} mins. "
                    f"Attempt {state['stale_event_count']} of {self.max_stale_attempts}."
                ),
                title="MPG Stale Data Alert",
                priority=1,
            )
        except Exception:
            self._log.exception(f"[{transport_id}] Failed sending stale data notification.")

    def _log_batch_debug(self, points: list[InfluxPoint], verb: str) -> None:
        """Emit structured debug lines for a batch of point dicts."""
        sample_field_names: list[str] = [
            "vacr", "VacR", "soc", "SOC", "fwcode", "FWCode",
            "vbat", "Vbat", "pinv", "Pinv",
        ]

        serial_numbers: list[str | None] = []
        sample_values: list[dict[str, object] | str] = []

        for point in points:
            raw_tags: object = point.get("tags", {})
            if isinstance(raw_tags, dict):
                tags: dict[str, str] = cast(dict[str, str], raw_tags)
            else:
                tags = {}
            serial_numbers.append(tags.get("device_serial_number", None))

            raw_fields: object = point.get("fields", {})
            if isinstance(raw_fields, dict):
                fields: dict[str, int | float | str] = cast(dict[str, int | float | str], raw_fields)
            else:
                fields = {}

            sample_data: dict[str, object] = {k: fields[k] for k in sample_field_names if k in fields}

            if sample_data:
                sample_values.append(sample_data)
            elif fields:
                sample_values.append(f"No sample fields found. Available fields: {list(fields.keys())[:10]}")
            else:
                sample_values.append("No fields found")

        serial_str: str = ",".join(s for s in serial_numbers if s is not None)
        self._log.info(f"{verb} {len(points)} points to InfluxDB (serial numbers: {serial_str})")

        for i, (serial, samples) in enumerate(zip(serial_numbers, sample_values)):
            raw_point_tags: object = points[i].get("tags", {})
            if isinstance(raw_point_tags, dict):
                point_tags: dict[str, str] = cast(dict[str, str], raw_point_tags)
            else:
                point_tags = {}

            transport_name: str = point_tags.get("transport", "unknown")
            self._log.debug(f"Point {i+1} tags: {point_tags}")

            if isinstance(samples, dict):
                sample_str: str = ",".join(f"{k}={v}" for k, v in samples.items())
                self._log.debug(f"Point {i+1} ({serial}) from {transport_name}: {sample_str}")
            else:
                self._log.debug(f"Point {i+1} ({serial}) from {transport_name}: {samples}")


    def _process_and_store_data(self, data: DataPayload, from_transport: transport_base) -> None:
        """Build a point and place it in the persistent backlog (offline path).

        Any points still pending in the write batch are moved into the backlog first,
        so every point is stored exactly once and in capture order.
        """
        if not self.enable_persistent_storage:
            self._log.warning("Persistent storage disabled, data will be lost")
            return

        point: InfluxPoint = self._create_influxdb_point(data, from_transport)
        self._drain_batch_to_backlog()
        self._add_points_to_backlog([point])

    def _process_and_write_data(self, data: DataPayload, from_transport: transport_base) -> None:
        """Build a point and add it to the write batch (online path)."""
        point: InfluxPoint = self._create_influxdb_point(data, from_transport)

        should_flush: bool = False
        with self._batch_lock:
            self.batch_points.append(point)
            current_time: float = time.time()
            if (len(self.batch_points) >= self.batch_size or
                    (current_time - self.last_batch_time) >= self.batch_timeout):
                should_flush = True

        if should_flush:
            self._flush_batch()

    @staticmethod
    def _influx_type_of(value: object) -> str:
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, int):
            return "integer"
        if isinstance(value, float):
            return "float"
        return "string"

    def _resolve_field_conflicts(self, points: list[InfluxPoint]) -> list[InfluxPoint]:
        """Suffix any field previously rejected by InfluxDB for a type conflict with `_<transport_name>`."""
        if not self._measurement_field_types:
            return points

        resolved: list[InfluxPoint] = []
        for point in points:
            meas: str = str(point.get("measurement") or self.measurement)
            known_types: dict[str, str] | None = self._measurement_field_types.get(meas)
            if not known_types:
                resolved.append(point)
                continue

            raw_tags: object = point.get("tags", {})
            tags: dict[str, str] = cast(dict[str, str], raw_tags) if isinstance(raw_tags, dict) else {}
            suffix: str = tags.get("transport", "").removeprefix("transport.").strip()

            raw_fields: object = point.get("fields", {})
            fields: dict[str, object] = cast(dict[str, object], raw_fields) if isinstance(raw_fields, dict) else {}

            new_fields: dict[str, object] = {}
            for key, val in fields.items():
                val_type: str = self._influx_type_of(val)
                existing_type: str | None = known_types.get(key)
                if existing_type is not None and existing_type != val_type and suffix:
                    suffixed_key: str = f"{key}_{suffix}"
                    self._log.debug(
                        f"InfluxDB field type conflict on '{meas}.{key}' ({val_type} != {existing_type}); "
                        f"renaming to '{suffixed_key}'"
                    )
                    new_fields[suffixed_key] = val
                else:
                    new_fields[key] = val

            updated_point: InfluxPoint = dict(point)
            updated_point["fields"] = new_fields
            resolved.append(updated_point)
        return resolved


    def _learn_conflict_from_error(self, err: Exception) -> bool:
        """Parse InfluxDB HTTP 400 field type conflict error and update _measurement_field_types.
        • First-time conflict handling: If two scrapers send conflicting types in the very same batch before
        SHOW FIELD KEYS knows about the field, InfluxDB returns HTTP 400 naming the conflicting field, measurement,
        and existing type.
        • Immediate retry without disconnecting: _learn_conflict_from_error() parses that error message, records the
        winning type in self._measurement_field_types, re-runs _resolve_field_conflicts() to suffix the conflicting
        point's field, and retries write_points() right away—leaving self.connected = True and keeping the backlog clear.
        """
        learned: bool = False
        matches: list[tuple[str, str, str]] = _FIELD_CONFLICT_RE.findall(str(err))
        for field_name, meas_name, existing_type in matches:
            known: dict[str, str] = self._measurement_field_types.get(meas_name, {})
            if known.get(field_name) == existing_type.lower():
                # Already learned. Reporting it again would make the caller retry a write that renaming cannot fix.
                continue
            self._measurement_field_types.setdefault(meas_name, {})[field_name] = existing_type.lower()
            msg: str = (
                f"InfluxDB schema conflict detected on '{meas_name}.{field_name}' "
                f"(already exists as {existing_type}); will suffix future conflicting points with transport name."
            )
            self._log.warning(msg)
            learned = True
        return learned

    def _write_points(self, points: list[InfluxPoint]) -> _WriteOutcome:
        """Send ``points`` to InfluxDB and say what became of them, without touching the connection state.

        • Type conflicts: points are first renamed by _resolve_field_conflicts(). When InfluxDB still answers HTTP 400
        with a conflict it has not been seen before, it is learned and the write retried, up to
        _MAX_CONFLICT_RETRIES times (the server names one field per rejection).
        • Oversized requests: HTTP 413 splits the points in half and writes each half; a single point that is still
        too large is rejected.
        • Any other 4xx answer that describes the data (for example a line-protocol parse failure) is a rejection:
        the points are logged and dropped, because resending them can never succeed.
        • Authentication, missing-database, throttling and timeout answers, 5xx answers and network errors mean
        the server cannot take the write now: UNAVAILABLE, so the caller keeps the points.
        """
        client: Any = self.client  # influxdb client methods are untyped
        if client is None:
            return _WriteOutcome.UNAVAILABLE
        if not points:
            return _WriteOutcome.WRITTEN

        for _ in range(_MAX_CONFLICT_RETRIES + 1):
            candidate: list[InfluxPoint] = self._resolve_field_conflicts(points)
            try:
                client.write_points(candidate)
            except InfluxDBClientError as e:
                code: int | None = getattr(e, "code", None)
                if code == 400 and self._learn_conflict_from_error(e):
                    continue
                if code == 413 and len(points) > 1:
                    middle: int = len(points) // 2
                    halves: list[_WriteOutcome] = [
                        self._write_points(points[:middle]),
                        self._write_points(points[middle:]),
                    ]
                    if _WriteOutcome.UNAVAILABLE in halves:
                        return _WriteOutcome.UNAVAILABLE
                    return _WriteOutcome.WRITTEN if _WriteOutcome.WRITTEN in halves else _WriteOutcome.REJECTED
                if code is not None and 400 <= code < 500 and code not in _RETRYABLE_CLIENT_ERROR_CODES:
                    reject_msg: str = f"InfluxDB rejected {len(points)} point(s): {e}. Discarding them, as resending cannot succeed."
                    self._log.error(reject_msg)
                    return _WriteOutcome.REJECTED
                unavailable_msg: str = f"InfluxDB could not accept {len(points)} point(s) right now: {e}"
                self._log.error(unavailable_msg)
                return _WriteOutcome.UNAVAILABLE
            except Exception as e:
                network_msg: str = f"Failed to write {len(points)} point(s) to InfluxDB: {e}"
                self._log.error(network_msg)
                return _WriteOutcome.UNAVAILABLE
            else:
                return _WriteOutcome.WRITTEN

        give_up_msg: str = (
            f"InfluxDB still reported field type conflicts after {_MAX_CONFLICT_RETRIES} rename rounds; "
            f"discarding {len(points)} point(s)."
        )
        self._log.error(give_up_msg)
        return _WriteOutcome.REJECTED



    def _flush_batch(self) -> None:
        """Flush the current batch of points to InfluxDB.

        Only a write the server could not take (see _write_points) is treated as a connection problem and sent
        through reconnect-and-retry. Points the server refuses for a data reason are discarded with an error log
        and never change self.connected.
        """
        with self._batch_lock:
            if not self.batch_points:
                return
            points_to_write: list[InfluxPoint] = self.batch_points.copy()
            self.batch_points = []

        if not self._check_connection():
            self._log.warning("Not connected to InfluxDB, storing batch in backlog")
            self._add_points_to_backlog(points_to_write)
            return

        outcome: _WriteOutcome = self._write_points(points_to_write)
        if outcome is _WriteOutcome.WRITTEN:
            self._log_batch_written(points_to_write, "Wrote")
        elif outcome is _WriteOutcome.UNAVAILABLE:
            self._retry_batch_after_reconnect(points_to_write)

    def _log_batch_written(self, points: list[InfluxPoint], verb: str) -> None:
        """Log a delivered batch (detail at DEBUG, a one-line count otherwise) and stamp the last-write time."""
        if self._log.isEnabledFor(logging.DEBUG):
            self._log_batch_debug(points, verb)
        else:
            msg: str = f"{verb} {len(points)} points to InfluxDB"
            self._log.info(msg)
        self.last_batch_time = time.time()

    def _retry_batch_after_reconnect(self, points_to_write: list[InfluxPoint]) -> None:
        """Attempt to reconnect and rewrite a batch the server could not take, falling back to the persistent backlog."""
        if self._attempt_reconnect():
            outcome: _WriteOutcome = self._write_points(points_to_write)
            if outcome is _WriteOutcome.WRITTEN:
                self._log_batch_written(points_to_write, "Successfully wrote (after reconnect)")
            elif outcome is _WriteOutcome.UNAVAILABLE:
                self._log.error("Failed to write batch after reconnection; keeping it in the backlog")
                self._add_points_to_backlog(points_to_write)
                self.connected = False
        else:
            self._add_points_to_backlog(points_to_write)
            self.connected = False


    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def init_bridge(self, from_transport: transport_base) -> None:
        """Initialize bridge — not needed for InfluxDB output."""
        pass

    def _write_pending_on_close(self) -> None:
        """Shutdown path: write pending batch points if connected, otherwise persist them.

        Unlike _flush_batch this never attempts a reconnect, so shutdown/reload
        is never delayed by backoff sleeps.
        """
        with self._batch_lock:
            pending: list[InfluxPoint] = self.batch_points
            self.batch_points = []
        if not pending:
            return

        if self.connected and self.client is not None:
            client: Any = self.client  # influxdb client methods are untyped
            try:
                client.write_points(pending)
                self._log.info(f"Wrote {len(pending)} pending points to InfluxDB during shutdown")
            except Exception as e:
                self._log.error(f"Failed to write pending points during shutdown: {e}")
            else:
                return

        self._add_points_to_backlog(pending)

    def cleanup(self) -> None:
        """Called by the gateway on stop/reload: save pending points, close the client, mark disconnected."""
        self.close()
        super().cleanup()

    def close(self) -> None:
        """
        Gracefully terminate the connection.
        Writes (or backlogs) pending batch points and closes the client. Safe to call more than once.
        """
        if self._closed:
            return
        self._closed = True

        self._log.info("Closing InfluxDB v1 transport bridge...")

        if getattr(self, "batch_points", None):
            try:
                self._write_pending_on_close()
            except Exception as e:
                self._log.error(f"Failed to save pending points during close: {e}")

        client: InfluxDBClient | None = getattr(self, "client", None)
        if client is not None:
            try:
                if hasattr(client, "close"):
                    client.close()
                    self._log.debug("InfluxDB client connection closed.")
            except Exception as e:
                self._log.warning(f"Error during client connection close: {e}")
            finally:
                self.client = None

        self.connected = False
        self._log.info("InfluxDB v1 transport bridge closed cleanly.")


    def __del__(self) -> None:
        try:
            if hasattr(self, "close") and callable(getattr(self, "close", None)):
                self.close()
        except Exception as e:
            if hasattr(self, '_log'):
                try:
                    self._log.error(f"Exception in __del__: {e}")
                except Exception:
                    self._log.error(f"Exception in __del__: {e}")

"""
=============================================================================
Metrics Edit -- read/edit/delete admin operations for InfluxDB v1, the v1
counterpart of TimescaleDB's BridgeAdminManager (see classes/transports/
timescaledb.py). Lives in this module (not the web layer) per the same
separation the TimescaleDB admin screens use: routers/influxdb.py and
services/influxdb_service.py only orchestrate HTTP/staging concerns,
every actual InfluxDB read/write happens here, against a live
influxdb_out bridge instance.

InfluxDB v1 has no SQL-style UPDATE or per-field DELETE -- both operations
below work within what InfluxQL actually supports:

  - "Editing" a value means re-writing a point at the exact same
    measurement + tag set + timestamp with just the corrected field.
    InfluxDB's TSM storage engine merges writes per-field at that exact
    (series, timestamp) key, so a re-write containing only the corrected
    field leaves every other field already stored at that timestamp
    untouched -- there is no other way to change one stored value.
  - InfluxQL's DELETE statement filters by tag values and time only,
    never by field, so "delete" here removes the ENTIRE point (every
    field) at each matching timestamp for the selected device -- not
    just the one field chosen in the UI. See edit_metric_values' own
    docstring for how this is surfaced to the admin.
=============================================================================
"""
# InfluxQL field types, as reported by SHOW FIELD KEYS -- used only by
# _coerce_v1_field_value to basic-validate a Metrics Edit replacement value
# before it's written.

_INFLUX_V1_FIELD_TYPES: frozenset[str] = frozenset({"float", "integer", "string", "boolean"})


def _coerce_v1_field_value(value: object, field_type: str | None) -> float | int | str | bool:
    """
    Basic validation/coercion of one admin-entered Metrics Edit replacement
    value against an InfluxDB v1 field's reported type (SHOW FIELD KEYS'
    fieldType: "float", "integer", "string", or "boolean") before
    InfluxV1AdminManager.edit_metric_values() writes it. A value that
    doesn't fit the reported type is rejected outright rather than
    silently reinterpreted, since this writes directly to historical data
    with no further review step once committed.

    field_type=None (a field SHOW FIELD KEYS didn't report, which shouldn't
    normally happen for a field the admin picked from that same listing) is
    treated permissively: numeric-looking input becomes a float, anything
    else is kept as a string.

    Returns:
        The value coerced to the Python type that matches field_type.

    Raises:
        ValueError: value doesn't parse as the reported type, or (for
                    "integer") isn't a whole number.
    """
    if field_type is None or field_type not in _INFLUX_V1_FIELD_TYPES:
        if isinstance(value, str):
            return value
        try:
            return float(cast(Any, value))
        except (TypeError, ValueError):
            return str(value)

    if field_type == "string":
        return str(value)

    if field_type == "boolean":
        if isinstance(value, bool):
            return value
        text_val: str = str(value).strip().lower()
        if text_val in ("true", "t", "1", "yes", "on"):
            return True
        if text_val in ("false", "f", "0", "no", "off"):
            return False
        msg: str = f"'{value}' is not a valid boolean for a BOOLEAN field (use true/false)."
        raise ValueError(msg)

    # "float" or "integer" -- both numeric.
    try:
        parsed: float = float(cast(Any, value))
    except (TypeError, ValueError):
        msg = f"'{value}' is not a valid number for a {field_type.upper()} field."
        raise ValueError(msg) from None

    if field_type == "integer":
        if not parsed.is_integer():
            msg = f"'{value}' is not a whole number, but this field is INTEGER."
            raise ValueError(msg)
        return int(parsed)

    return parsed


@dataclass
class InfluxV1MetricEditDevice:
    """One device with existing points in a measurement, for the Metrics Edit device picker."""
    device_identifier: str
    device_name: str | None


@dataclass
class InfluxV1MetricEditField:
    """One field key in a measurement, for the Metrics Edit field picker."""
    name: str
    field_type: str | None  # "float" | "integer" | "string" | "boolean", per SHOW FIELD KEYS


@dataclass
class InfluxV1ValueSample:
    """One matched (time, value) pair for the given field, for the Metrics Edit preview."""
    time_iso: str
    value: float | int | str | bool | None


@dataclass
class InfluxV1EditPreview:
    """Read-only preview of what an InfluxV1AdminManager.edit_metric_values() call would affect."""
    row_count: int
    sample: list[InfluxV1ValueSample]


@dataclass
class InfluxV1EditResult:
    """Outcome of an InfluxV1AdminManager.edit_metric_values() call."""
    measurement: str
    device_identifier: str
    action: Literal["delete", "set_value"]
    field_name: str | None          # None for "delete" -- see class docstring: v1 delete drops the whole point
    new_value: float | int | str | bool | None
    start_time: datetime
    end_time: datetime
    points_affected: int


class InfluxV1AdminManager:
    """
    Read/edit/delete admin operations against one live influxdb_out (v1)
    bridge's stored data, for the "InfluxDB -> Metrics Edit 1.x" admin
    screen. See the module-level comment above for what "edit" and
    "delete" actually mean on InfluxDB v1.

    Usage:
        admin_mgr = InfluxV1AdminManager(bridge)
        measurements = admin_mgr.list_metric_edit_measurements()
        devices = admin_mgr.list_metric_edit_devices("device_data")
        fields = admin_mgr.list_metric_edit_fields("device_data")
        preview = admin_mgr.preview_metric_edit("device_data", "4066670074", "cap_remaining", start, end)
        result = admin_mgr.edit_metric_values(
            "device_data", "4066670074", "set_value", start, end, field_name="cap_remaining", new_value=80,
        )
    """

    def __init__(self, bridge: influxdb_out) -> None:
        self._bridge: influxdb_out = bridge
        self._log: logging.Logger = logging.getLogger(__name__)

    @property
    def _client(self) -> InfluxDBClient:
        """The bridge's live client, or raises if the bridge isn't connected."""
        client: InfluxDBClient | None = self._bridge.client
        if client is None:
            raise RuntimeError("Not connected to InfluxDB -- bridge must be connected before editing metric values.")
        return client

    # -------------------------
    # Read-only listing for the UI
    # -------------------------

    def list_metric_edit_measurements(self) -> list[str]:
        """Returns every measurement on this bridge's database, for the Metrics Edit measurement picker."""
        result: ResultSet = self._client.query(  # type: ignore[reportUnknownMemberType]
            f"SHOW MEASUREMENTS ON {quote_ident(self._bridge.database)}"
        )
        names: list[str] = [
            cast(str, p["name"]) for p in result.get_points() if "name" in p  # type: ignore[reportUnknownMemberType]
        ]
        names.sort()
        return names

    def list_metric_edit_devices(self, measurement: str) -> list[InfluxV1MetricEditDevice]:
        """
        Returns every device_identifier recorded in `measurement`, for the
        Metrics Edit device picker.

        Uses SHOW TAG VALUES, which is answered from InfluxDB's series
        index alone -- it never reads a single data point, so it returns
        near-instantly even on a very large measurement (the same class of
        metadata query as SHOW FIELD KEYS). The previous implementation
        ran "SELECT * ... GROUP BY device_identifier, device_name LIMIT 1",
        which has to fetch the first point of every series across every
        shard and was very slow on big measurements.

        device_name is deliberately left None here: SHOW TAG VALUES cannot
        pair values from two tag keys. Call get_metric_edit_device_name()
        once a device has been picked to resolve its friendly name.
        """
        query: str = f'SHOW TAG VALUES FROM {quote_ident(measurement)} WITH KEY = "device_identifier"'  # noqa: S608
        result: ResultSet = self._client.query(query, database=self._bridge.database)  # type: ignore[reportUnknownMemberType]

        # get_points() yields Unknown-typed items -- collected into an
        # explicitly dict[str, object]-typed list first (same pattern as
        # list_metric_edit_fields below) so every access after it is fully typed.
        points: list[dict[str, object]] = list(result.get_points())  # type: ignore[reportUnknownMemberType]
        identifiers: set[str] = set()
        for point in points:
            value: object = point.get("value")
            if isinstance(value, str) and value:
                identifiers.add(value)
        return [InfluxV1MetricEditDevice(device_identifier=i, device_name=None) for i in sorted(identifiers)]

    def get_metric_edit_device_name(self, measurement: str, device_identifier: str) -> str | None:
        """
        Returns the device_name tag value(s) recorded alongside one
        device_identifier in `measurement`, or None if it has no device_name.

        Index-only like list_metric_edit_devices(). If a device has been
        recorded under more than one name (e.g. it was renamed), the
        distinct names are joined with " / ". device_identifier is passed as
        an InfluxQL bind param, never string-interpolated.
        """
        query: str = (
            f'SHOW TAG VALUES FROM {quote_ident(measurement)} '  # noqa: S608
            'WITH KEY = "device_name" WHERE "device_identifier" = $device_id'
        )
        result: ResultSet = self._client.query(  # type: ignore[reportUnknownMemberType]
            query, bind_params={"device_id": device_identifier}, database=self._bridge.database
        )
        points: list[dict[str, object]] = list(result.get_points())  # type: ignore[reportUnknownMemberType]
        names: set[str] = set()
        for point in points:
            value: object = point.get("value")
            if isinstance(value, str) and value:
                names.add(value)
        return " / ".join(sorted(names)) if names else None

    def list_metric_edit_fields(self, measurement: str) -> list[InfluxV1MetricEditField]:
        """Returns every field key (and its reported type) in `measurement`, for the Metrics Edit field picker."""
        query: str = f"SHOW FIELD KEYS FROM {quote_ident(measurement)}"
        result: ResultSet = self._client.query(query, database=self._bridge.database)  # type: ignore[reportUnknownMemberType]

        # get_points() yields Unknown-typed items -- collected into an
        # explicitly dict[str, object]-typed list first (same pattern used
        # everywhere else in this file, e.g. list_metric_edit_devices'
        # tag_map) so every subsequent [...]/.get() access below is fully
        # typed, rather than needing its own per-call type: ignore.
        points: list[dict[str, object]] = list(result.get_points())  # type: ignore[reportUnknownMemberType]

        fields: list[InfluxV1MetricEditField] = [
            InfluxV1MetricEditField(name=cast(str, p["fieldKey"]), field_type=cast(Optional[str], p.get("fieldType")))
            for p in points
            if "fieldKey" in p
        ]
        fields.sort(key=lambda f: f.name)
        return fields

    def preview_metric_edit(
        self,
        measurement: str,
        device_identifier: str,
        field_name: str,
        start_time: datetime,
        end_time: datetime,
        sample_limit: int = 25,
        ) -> InfluxV1EditPreview:
        """
        Read-only count + small sample of what an edit_metric_values()
        "set_value" call with the same arguments would affect -- lets the
        Metrics Edit screen show the admin what's about to change before
        they stage it. Never writes or deletes anything.

        device_identifier and the time bounds are passed as InfluxQL bind
        params ($device_id/$start/$end), never string-interpolated --
        measurement and field_name are SQL-identifier-like (embedded via
        quote_ident) and must already be validated against
        list_metric_edit_measurements()/list_metric_edit_fields() by the
        caller, same discipline TimescaleDB's wide-column whitelisting
        uses for the same reason.

        Raises:
            ValueError: end_time before start_time.
        """
        if end_time < start_time:
            raise ValueError("End time must not be before start time.")

        quoted_measurement: str = quote_ident(measurement)
        quoted_field: str = quote_ident(field_name)
        bind_params: dict[str, str] = {
            "device_id": device_identifier,
            "start": start_time.isoformat(),
            "end": end_time.isoformat(),
        }

        count_query: str = (
            f"SELECT COUNT({quoted_field}) AS matching_count FROM {quoted_measurement} "  # noqa: S608
            "WHERE device_identifier = $device_id AND time >= $start AND time <= $end"
        )
        count_result: ResultSet = self._client.query(  # type: ignore[reportUnknownMemberType]
            count_query, bind_params=bind_params, database=self._bridge.database
        )
        count_points: list[dict[str, object]] = list(count_result.get_points())  # type: ignore[reportUnknownMemberType]
        row_count: int = 0
        if count_points:
            # InfluxQL names an unaliased COUNT(...) column "count", never
            # after the field it counted -- looking it up by field_name
            # (as an earlier version of this code did) always misses and
            # silently reports 0 matches regardless of how many points
            # actually match. Aliasing it explicitly above removes any
            # doubt about the column name to look up here.
            raw_count: object = count_points[0].get("matching_count")
            row_count = int(cast(Any, raw_count)) if raw_count is not None else 0

        sample_query: str = (
            f"SELECT time, {quoted_field} FROM {quoted_measurement} "  # noqa: S608
            "WHERE device_identifier = $device_id AND time >= $start AND time <= $end "
            f"ORDER BY time DESC LIMIT {int(sample_limit)}"
        )
        sample_result: ResultSet = self._client.query(  # type: ignore[reportUnknownMemberType]
            sample_query, bind_params=bind_params, database=self._bridge.database, epoch="ns"
        )
        sample: list[InfluxV1ValueSample] = []
        for point in sample_result.get_points():  # type: ignore[reportUnknownMemberType]
            point_map: dict[str, object] = cast(dict[str, object], point)
            time_ns: object = point_map.get("time")
            time_iso: str = self._ns_to_iso(cast(Optional[int], time_ns))
            sample.append(InfluxV1ValueSample(time_iso=time_iso, value=cast(Any, point_map.get(field_name))))

        return InfluxV1EditPreview(row_count=row_count, sample=sample)

    def _ns_to_iso(self, time_ns: int | None) -> str:
        """
        Formats a nanosecond epoch timestamp (as returned by a query with
        epoch="ns") as an ISO 8601 string in this bridge's own configured
        machine_timezone -- "UTC" if use_utc_timestamp is set, otherwise
        the local zone influxdb_out itself stamps every written point's
        time with (see influxdb_out.__init__). Using anything else here
        (UTC unconditionally, say) would show preview timestamps in a
        different zone than the Start/End range the admin just typed,
        which routers/influxdb.py's _parse_local_datetime() interprets in
        this exact same machine_timezone.
        """
        if time_ns is None:
            return ""
        tz: ZoneInfo = ZoneInfo(self._bridge.machine_timezone)
        return datetime.fromtimestamp(time_ns / 1e9, tz=tz).isoformat()

    # -------------------------
    # Edit / delete
    # -------------------------

    def edit_metric_values(
        self,
        measurement: str,
        device_identifier: str,
        action: Literal["delete", "set_value"],
        start_time: datetime,
        end_time: datetime,
        field_name: str | None = None,
        new_value: object = None,
        ) -> InfluxV1EditResult:
        """
        Edits or deletes existing points for one device over [start_time,
        end_time] in `measurement`.

          - "set_value": queries every point matching device_identifier in
            range (grouped by every tag, so each distinct series' exact
            tag set is known), then re-writes ONE point per matched point
            containing that series' full original tag set, the original
            timestamp, and ONLY the corrected field -- InfluxDB's TSM
            engine merges per-field at that (series, timestamp) key, so
            every other field already stored at that timestamp is left
            untouched.
          - "delete": runs InfluxQL DELETE FROM <measurement> WHERE
            device_identifier = ... AND time BETWEEN ... -- InfluxQL's
            DELETE has no field predicate, so this removes the ENTIRE
            point (every field) at each matching timestamp for this
            device, not just one field. field_name/new_value are ignored
            for this action; the number of points about to be removed is
            counted with a COUNT(*) query first (best-effort -- DELETE
            itself reports no affected-row count).

        Args:
            measurement: the measurement to edit.
            device_identifier: the device (via its device_identifier tag)
                        whose points are being edited.
            action: "delete" or "set_value".
            start_time / end_time: inclusive bounds on time.
            field_name: required for "set_value" -- must be one of
                        list_metric_edit_fields(measurement)'s names.
            new_value: required for "set_value"; ignored for "delete".

        Returns:
            InfluxV1EditResult summarizing what happened.

        Raises:
            ValueError: end_time before start_time, an unknown action,
                        "set_value" without field_name/new_value, or
                        new_value doesn't fit the field's reported type.
            RuntimeError: bridge isn't connected (see the _client property).
            Exception: any failure querying/writing is logged and re-raised.
        """
        if end_time < start_time:
            raise ValueError("End time must not be before start time.")
        if action not in ("delete", "set_value"):
            msg: str = f"Unknown action '{action}' -- expected 'delete' or 'set_value'."
            raise ValueError(msg)
        if action == "set_value":
            if not field_name:
                raise ValueError("field_name is required when action is 'set_value'.")
            if new_value is None:
                raise ValueError("new_value is required when action is 'set_value'.")

        quoted_measurement: str = quote_ident(measurement)
        bind_params: dict[str, str] = {
            "device_id": device_identifier,
            "start": start_time.isoformat(),
            "end": end_time.isoformat(),
        }

        try:
            if action == "delete":
                points_affected: int = self._count_points_in_range(measurement, device_identifier, start_time, end_time)

                delete_query: str = (
                    f"DELETE FROM {quoted_measurement} "  # noqa: S608
                    "WHERE device_identifier = $device_id AND time >= $start AND time <= $end"
                )
                self._client.query(  # type: ignore[reportUnknownMemberType]
                    delete_query, bind_params=bind_params, database=self._bridge.database, method="POST"
                )

                self._log.info(
                    f"InfluxV1AdminManager: deleted points (every field) for device '{device_identifier}' in "
                    f"'{measurement}' over [{start_time}, {end_time}] -- ~{points_affected} point(s)."
                )
                return InfluxV1EditResult(
                    measurement=measurement, device_identifier=device_identifier, action=action,
                    field_name=None, new_value=None, start_time=start_time, end_time=end_time,
                    points_affected=points_affected,
                )

            # action == "set_value" -- field_name/new_value already validated non-empty above.
            resolved_field_name: str = cast(str, field_name)
            field_type: str | None = self._lookup_field_type(measurement, resolved_field_name)
            coerced_value: float | int | str | bool = _coerce_v1_field_value(new_value, field_type)

            fetch_query: str = (
                f"SELECT * FROM {quoted_measurement} "  # noqa: S608
                "WHERE device_identifier = $device_id AND time >= $start AND time <= $end GROUP BY *"
            )
            fetch_result: ResultSet = self._client.query(  # type: ignore[reportUnknownMemberType]
                fetch_query, bind_params=bind_params, database=self._bridge.database, epoch="ns"
            )

            rewrite_points: list[InfluxPoint] = []
            for (_series_name, tags), points in fetch_result.items():  # type: ignore[reportUnknownMemberType]
                tag_map: dict[str, str] = cast(dict[str, str], tags) if tags else {}
                for point in points:  # type: ignore[reportUnknownMemberType]
                    point_map: dict[str, object] = cast(dict[str, object], point)
                    time_ns: object = point_map.get("time")
                    if time_ns is None:
                        continue
                    rewrite_points.append({
                        "measurement": measurement,
                        "tags": dict(tag_map),
                        "fields": {resolved_field_name: coerced_value},
                        "time": int(cast(Any, time_ns)),
                    })

            if rewrite_points:
                self._client.write_points(rewrite_points, database=self._bridge.database)  # type: ignore[reportUnknownMemberType]

            self._log.info(
                f"InfluxV1AdminManager: set '{resolved_field_name}' = {coerced_value!r} for device "
                f"'{device_identifier}' in '{measurement}' over [{start_time}, {end_time}] -- "
                f"{len(rewrite_points)} point(s) rewritten."
            )
            return InfluxV1EditResult(
                measurement=measurement, device_identifier=device_identifier, action=action,
                field_name=resolved_field_name, new_value=coerced_value, start_time=start_time, end_time=end_time,
                points_affected=len(rewrite_points),
            )

        except Exception as e:
            self._log.error(
                f"InfluxV1AdminManager.edit_metric_values failed for '{measurement}' device "
                f"'{device_identifier}': {e}"
            )
            raise

    def _lookup_field_type(self, measurement: str, field_name: str) -> str | None:
        """Best-effort lookup of one field's reported type, for _coerce_v1_field_value. None if not found."""
        for field in self.list_metric_edit_fields(measurement):
            if field.name == field_name:
                return field.field_type
        return None

    def validate_metric_edit_value(
        self, measurement: str, field_name: str | None, action: Literal["delete", "set_value"], new_value: object
        ) -> None:
        """
        Read-only type-check of a "set_value" edit's replacement value
        before it's staged -- looks up field_name's reported type (SHOW
        FIELD KEYS) and runs it through the same _coerce_v1_field_value()
        edit_metric_values() will run at commit time, without querying or
        writing any point data. A no-op for action == "delete" (no value
        to validate). Purely advisory: edit_metric_values() re-validates
        again at commit time regardless, since the field's reported type
        can still change between staging and commit.

        Raises:
            ValueError: action == "set_value" with no field_name/new_value,
                        or new_value doesn't fit the field's reported type.
        """
        if action != "set_value":
            return
        if not field_name:
            raise ValueError("field_name is required when action is 'set_value'.")
        if new_value is None:
            raise ValueError("new_value is required when action is 'set_value'.")
        field_type: str | None = self._lookup_field_type(measurement, field_name)
        _coerce_v1_field_value(new_value, field_type)

    def _count_points_in_range(
        self, measurement: str, device_identifier: str, start_time: datetime, end_time: datetime
        ) -> int:
        """
        Best-effort count of points matching device_identifier in
        [start_time, end_time] -- used to report how many points a
        "delete" is about to remove, since InfluxQL's DELETE itself
        reports no affected-row count. COUNT(*) on InfluxDB v1 returns one
        count per field column, not a single row count (not every point
        necessarily has every field); the highest of those per-field
        counts is used as the representative point estimate, same
        approach get_storage_overview() already uses.
        """
        query: str = (
            f"SELECT COUNT(*) FROM {quote_ident(measurement)} "  # noqa: S608
            "WHERE device_identifier = $device_id AND time >= $start AND time <= $end"
        )
        bind_params: dict[str, str] = {
            "device_id": device_identifier, "start": start_time.isoformat(), "end": end_time.isoformat(),
        }
        try:
            result: ResultSet = self._client.query(  # type: ignore[reportUnknownMemberType]
                query, bind_params=bind_params, database=self._bridge.database
            )
            points: list[dict[str, object]] = list(result.get_points())  # type: ignore[reportUnknownMemberType]
            if not points:
                return 0
            field_counts: list[int] = [
                int(cast(Any, v)) for k, v in points[0].items() if k != "time" and isinstance(v, (int, float))
            ]
            return max(field_counts) if field_counts else 0
        except Exception as e:
            self._log.warning(f"_count_points_in_range: COUNT(*) failed for '{measurement}': {e}")
            return 0
