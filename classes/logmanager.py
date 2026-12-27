# Description: logmanager.py
# File: logmanager.py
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

"""logmanager.py

The single home of MPG's log start-up: where the log goes, which records are kept, and what is
removed from them.

Everything that configures Python's ``logging`` for the gateway lives here so there is one place to read
and one place to change:

* **Handlers** -- ``LogManager.setup`` builds the root logger from the ``[logging]`` section of
  ``config.cfg`` (rotating file or console, formatter, level) and returns the log file's path.
* **Handler filters** -- attached to the *handlers* (not to individual loggers, which would miss records
  from child loggers) so they see every record that is written, whichever library produced it, including
  records that arrive through the WebServer's queue:

  * ``NoiseFilter`` drops the log lines listed in ``_NOISE_RULES``.  The first rule removes the D-Bus
    ``PropertiesChanged`` signals that report nothing but a Bluetooth signal strength (``RSSI``): ``bleak``
    logs one for every advertisement at DEBUG, which buries everything else in the log.
  * ``SecretRedactionFilter`` keeps credentials out of the log (see below).

* **Logger filters and levels** -- ``UvicornInfoRenameFilter`` and ``InfluxDBLogAliaser`` rename the logger
  of records that would otherwise be confusing, and ``_QUIET_LOGGERS`` caps chatty third-party libraries.
* **WebServer logging** -- ``LogManager.install_webserver_logging`` merges uvicorn, FastAPI, Alembic,
  SQLAlchemy and ``bleak`` records into the central log through a non-blocking queue.

Redaction
---------
Third-party libraries log things MPG never chose to log: ``httpx`` prints every request URL at INFO,
and a Telegram request URL *contains the bot token* (``https://api.telegram.org/bot<token>/getMe``);
at DEBUG, HTTP and database clients can print headers, connection strings and settings dictionaries.
A log is the file people attach to bug reports, so it must not hold credentials.

Exception tracebacks are kept in full -- frames, file names, line numbers, source lines and the exception
type and message -- and only a credential found inside one is replaced.  Source lines are code, not data,
so inside a traceback frame only the unmistakable secret shapes are applied (a token, a ``Bearer`` value,
URL credentials, a registered secret), never the ``password=...`` / ``'token': ...`` patterns, which would
rewrite the code being shown (``password=password`` is not a leak).  It redacts in two complementary ways:

* **Patterns** for well-known shapes: Telegram bot tokens, ``Bearer``/``Basic`` credentials,
  ``user:password@host`` in URLs, ``password=...`` / ``token=...`` pairs, and ``'password': '...'``
  entries in dumped dictionaries or JSON.
* **Known secrets**: every ``password``/``token``/``secret``/``api_key``/``user_key`` value in
  ``config.cfg`` is registered at startup (``register_config_secrets``) and replaced wherever it
  appears, in any format.  This is what catches a token in a place no pattern anticipated.

Redaction only changes what is written; it never changes what is sent.  Files written before this
filter existed are not rewritten, so old logs may still contain secrets.
"""
from __future__ import annotations

import logging
import logging.handlers
import queue
import re
import threading
from configparser import ConfigParser
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

REDACTED: str = "<redacted>"

_SECRET_KEY: str = r"(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?token|auth[_-]?token|bot[_-]?token|user[_-]?key|token)"  # noqa: S105 - a regex of option names, not a password

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Telegram Bot API URL: .../bot<digits>:<token>/method (also /file/bot...)
    (re.compile(r"(?i)\b(bot)\d{6,12}:[A-Za-z0-9_-]{30,}"), r"\1<redacted>"),
    # A bare Telegram-token-shaped string anywhere else
    (re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}"), REDACTED),
    # Authorization headers: Bearer <token>, Basic <base64>
    (re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}"), r"\1 <redacted>"),
    # Credentials embedded in a URL: scheme://user:password@host
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)([^/\s:@]+):([^@\s/]+)@"), r"\1\2:<redacted>@"),
    # key=value in query strings, form bodies and keyword arguments
    (re.compile(rf"(?i)\b({_SECRET_KEY})=([^&\s'\",;)\]}}]+)"), r"\1=<redacted>"),
    # 'key': 'value' / "key": "value" in dumped dicts and JSON
    (re.compile(rf"""(?i)((["'])(?:{_SECRET_KEY}|authorization)\2\s*:\s*)(["'])[^"']*\3"""), r"\1\3<redacted>\3"),
)

_MIN_SECRET_LENGTH: int = 6  # shorter values would mangle ordinary words; the key=value patterns still cover them
_secret_lock: threading.Lock = threading.Lock()
_secrets: set[str] = set()
_secrets_re: re.Pattern[str] | None = None


_NOT_SECRETS: frozenset[str] = frozenset({"true", "false", "none", "null", "yes", "no", "on", "off"})


def register_secret(value: str | None) -> None:
    """Replace ``value`` with ``<redacted>`` wherever it appears in a log record from now on."""
    global _secrets_re
    if not value or len(value.strip()) < _MIN_SECRET_LENGTH:
        return
    # A number or a flag is a setting, not a credential, and registering one would blank it out of every log line.
    if value.strip().isdigit() or value.strip().lower() in _NOT_SECRETS:
        return
    with _secret_lock:
        _secrets.add(value.strip())
        # Longest first, so a secret that contains another is replaced as a whole.
        _secrets_re = re.compile("|".join(re.escape(s) for s in sorted(_secrets, key=len, reverse=True)))


def register_config_secrets(cfg: ConfigParser) -> int:
    """
    Register every secret-looking value in ``config.cfg`` (any option whose name contains
    password, passwd, pwd, secret, token, api_key or user_key). Returns how many were registered.
    """
    # Whole words only: "telegram_bot_token" and "pushover_user_key" match, "max_tokens_free" does not.
    name_re: re.Pattern[str] = re.compile(rf"(?i)(?<![a-z0-9]){_SECRET_KEY}(?![a-z0-9])")
    count: int = 0
    for section in cfg.sections():
        for option in cfg.options(section):
            if name_re.search(option):
                value: str = cfg.get(section, option, raw=True, fallback="")
                before: int = len(_secrets)
                register_secret(value)
                count += len(_secrets) - before
    return count


def clear_secrets() -> None:
    """Forget every registered secret (used by tests)."""
    global _secrets_re
    with _secret_lock:
        _secrets.clear()
        _secrets_re = None


# The first four patterns are unmistakable secret shapes and are safe anywhere; the rest key off a NAME
# (password=, 'token':) and so would also match ordinary code such as ``login(password=password)``.
_SHAPE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = _PATTERNS[:4]
_FRAME_RE: re.Pattern[str] = re.compile(r'^\s*File ".*", line \d+')
_CODE_INDENT: str = "    "


def _redact_line(line: str, code: bool = False) -> str:
    for pattern, replacement in _SHAPE_PATTERNS if code else _PATTERNS:
        line = pattern.sub(replacement, line)
    known: re.Pattern[str] | None = _secrets_re
    if known is not None:
        line = known.sub(REDACTED, line)
    return line


def redact(text: str) -> str:
    """
    Return ``text`` with credentials replaced by ``<redacted>``.

    In multi-line text the source and caret lines that follow a traceback's ``File "...", line N`` header
    are code, so only the unmistakable secret shapes are applied to them (see the module docstring).
    """
    if "\n" not in text:
        return _redact_line(text)
    out: list[str] = []
    in_frame: bool = False
    for line in text.split("\n"):
        if _FRAME_RE.match(line):
            in_frame = True
            out.append(_redact_line(line))
        elif in_frame and line.startswith(_CODE_INDENT):
            out.append(_redact_line(line, code=True))
        else:
            in_frame = False
            out.append(_redact_line(line))
    return "\n".join(out)


class SecretRedactionFilter(logging.Filter):
    """Handler filter that redacts credentials from the message, exception text and stack of every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message: str = record.getMessage()
        except Exception:  # noqa: BLE001 - a malformed log call must not become a logging failure
            message = str(record.msg)
        redacted: str = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = None
        # Tracebacks are formatted later by the handler's formatter, which reuses exc_text if it is set.
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact(record.exc_text)
        if record.stack_info:
            record.stack_info = redact(record.stack_info)
        return True


@dataclass(frozen=True)
class NoiseRule:
    """
    One kind of log line that is not wanted in any log.

    A record is dropped when all of these hold: its logger name starts with ``logger_prefix`` (empty matches
    every logger), its message contains ``needle`` (a cheap substring test that runs first, because rules are
    evaluated for every record and DEBUG logging is high volume), and its message matches ``pattern``.
    """

    description: str
    needle: str
    pattern: re.Pattern[str]
    logger_prefix: str = ""

    def matches(self, record_name: str, message: str) -> bool:
        if self.logger_prefix and not record_name.startswith(self.logger_prefix):
            return False
        return self.needle in message and self.pattern.search(message) is not None


# Every log line to screen out of ALL logs (file, console and the WebServer queue).  To add one: append a
# NoiseRule here and a test in pytests/test_logmanager.py.  To silence a whole third-party logger instead of
# a message pattern, add its name to _QUIET_LOGGERS.
_NOISE_RULES: tuple[NoiseRule, ...] = (
    # A D-Bus signal that changed nothing but the signal strength, as logged by bleak's BlueZ backend, e.g.
    #   received D-Bus signal: org.freedesktop.DBus.Properties.PropertiesChanged (/org/bluez/hci0/dev_80_65_99_6F_7F_3A):
    #   ['org.bluez.Device1', {'RSSI': <dbus_fast.signature.Variant ('n', -82)>}, []]
    # The changed-properties dictionary must hold RSSI and nothing else, so a signal that also carries a
    # connection or service-data change is still logged.
    NoiseRule(
        description="BlueZ passive BLE advertisement PropertiesChanged signal",
        needle="PropertiesChanged",
        logger_prefix="bleak.backends.bluezdbus.manager",
        pattern=re.compile(
            r"PropertiesChanged\b.*'org\.bluez\.Device1',\s*\{"
            r"\s*'(?:RSSI|ServiceData|ManufacturerData|TxPower)'\s*:\s*<[^>]*>"
            r"(?:\s*,\s*'(?:RSSI|ServiceData|ManufacturerData|TxPower)'\s*:\s*<[^>]*>)*"
            r"\s*\},\s*\[\s*\]\s*\]$"
        ),
    ),
)

class NoiseFilter(logging.Filter):
    """Handler filter that drops every record matched by one of the ``NoiseRule`` entries."""

    def __init__(self, rules: tuple[NoiseRule, ...] = _NOISE_RULES) -> None:
        super().__init__()
        self._rules: tuple[NoiseRule, ...] = rules

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message: str = record.getMessage()
        except Exception:  # noqa: BLE001 - a malformed log call must not become a logging failure
            return True
        return not any(rule.matches(record.name, message) for rule in self._rules)


class UvicornInfoRenameFilter(logging.Filter):
    """
    Interceptors and renames the logger from 'uvicorn.error' to
    'uvicorn.info' ONLY when the log level is strictly INFO.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelname == "INFO" and record.name == "uvicorn.error":
            record.name = "uvicorn.info"
        return True


class InfluxDBLogAliaser(logging.Filter):
    """Logger filter that renames ``urllib3.connectionpool`` records to ``influxdb.connectionpool``."""

    def filter(self, record: logging.LogRecord) -> bool:
        # Check if a log comes from urllib3: not used for anything else in this class.
        # Change the urllib3 name to make log entries legible to users.
        if record.name == "urllib3.connectionpool" or "urllib3.connectionpool" in record.getMessage():
            record.name = "influxdb.connectionpool"
        return True  # let the log pass through


def install_redaction(logger: logging.Logger | None = None) -> int:
    """
    Attach SecretRedactionFilter to every handler of ``logger`` (default: the root logger) that does not
    already have one. Returns how many handlers were newly covered.
    """
    target: logging.Logger = logger if logger is not None else logging.getLogger()
    added: int = 0
    for handler in target.handlers:
        if not any(isinstance(f, SecretRedactionFilter) for f in handler.filters):
            handler.addFilter(SecretRedactionFilter())
            added += 1
    return added


def install_noise_filters(logger: logging.Logger | None = None) -> int:
    """
    Attach NoiseFilter to every handler of ``logger`` (default: the root logger) that does not already
    have one. Returns how many handlers were newly covered.

    The filter is inserted ahead of any other filter so a record that is going to be dropped is never
    redacted first.
    """
    target: logging.Logger = logger if logger is not None else logging.getLogger()
    added: int = 0
    for handler in target.handlers:
        if not any(isinstance(f, NoiseFilter) for f in handler.filters):
            handler.filters.insert(0, NoiseFilter())
            added += 1
    return added


# Third-party loggers capped at WARNING.  httpx logs every request URL at INFO, and a Telegram URL contains
# the bot token, so its per-request lines are not wanted in the log at all (MPG logs its own send/failure
# messages).  watchdog's inotify buffer and observer debug output is noise.
_QUIET_LOGGERS: tuple[str, ...] = ("httpx", "watchdog", "watchdog.observers.inotify_buffer")

# Third-party loggers whose records are redirected into the WebServer's non-blocking queue.
_INTERCEPTED_LOGGERS: tuple[str, ...] = (
    "uvicorn",
    "uvicorn.access",
    "uvicorn.error",
    "fastapi",
    "alembic",
    "sqlalchemy.engine",
    "bleak",
)


class LogManager:
    """
    Class-level log start-up for the whole application.

    Mirrors the pattern of ``MessageHandler.setup``: everything is a classmethod, state is class-level and
    ``setup`` is a no-op after its first call.
    """

    _initialized: bool = False
    # Set once, the first time setup() actually runs -- the single resolved, absolute path of the log file it
    # configured. main() reads this back (via the Protocol_Gateway instance's own .log_path, set from this in
    # __init__) instead of independently re-parsing [logging].log_dir/log_file from config.cfg a second time,
    # which previously risked disagreeing with this method's own resolution.
    _log_path: Path | None = None
    _queue_listener: logging.handlers.QueueListener | None = None

    @classmethod
    def setup(cls, cfg: ConfigParser, base_dir: Path) -> Path:
        """Scheduling path: N/A — setup, runs once regardless of read_mode.

        Configure the root logger from the ``[logging]`` section of ``cfg``. Class-level no-op after first call.

        Reads ``level``, ``log_dir``, ``log_file``, ``rotation``, ``backup_count``,
        ``when``, ``interval``, and ``max_bytes`` from ``[logging]``, falling back
        to ``[general].log_level`` and sensible defaults where keys are absent.
        Supports three rotation strategies: ``weekly`` (``TimedRotatingFileHandler``
        on a configurable weekday), ``daily`` (every 24 hours), and ``size``
        (``RotatingFileHandler`` with a byte cap).  Any other value falls back to
        a plain ``StreamHandler``.  Optionally adds a second console handler when
        ``[logging].console = true``.

        After the handlers exist, the handler filters are attached (``NoiseFilter`` and
        ``SecretRedactionFilter``), the ``_QUIET_LOGGERS`` are capped at WARNING and every secret in
        ``cfg`` is registered for redaction.

        ``base_dir`` — the directory containing protocol_gateway.py (what
        ``Protocol_Gateway.__init__`` already computes as its own ``base_dir``), used to
        resolve a relative ``log_dir`` deterministically instead of against
        the process's current working directory (which varies by how MPG
        is launched -- CLI from an arbitrary shell location, Docker with
        its own WORKDIR, a systemd unit with its own WorkingDirectory --
        and previously made the actual on-disk log location unpredictable).

        A relative ``log_dir`` (the default, "logs") is resolved as a
        *sister* folder to the project root -- ``base_dir.parent /
        log_dir`` -- not a child of it: this keeps logs out of both the
        application folder and the git repository by default, for both the
        CLI and Docker entry points. An absolute ``log_dir`` in config.cfg
        is honored exactly as given, opting fully out of this.

        Returns the resolved, absolute Path of the log file. Idempotent per
        ``_initialized`` — a second call returns the same Path
        without redoing any setup, so callers never need to guess or
        re-derive it themselves from a second, independent config read.
        """
        if cls._initialized:
            assert cls._log_path is not None, (
                "LogManager._initialized is True but _log_path was never set -- "
                "this should be unreachable."
            )
            return cls._log_path

        # Read logging config
        # Single source of truth for runtime logger threshold:
        level_name: str = cfg.get(
            "logging",
            "level",
            fallback=cfg.get("general", "log_level", fallback="INFO"),
        ).strip().upper()
        level: int = getattr(logging, level_name, logging.INFO)

        log_dir_cfg: str = cfg.get("logging", "log_dir", fallback="logs")
        log_dir: Path = Path(log_dir_cfg)
        if not log_dir.is_absolute():
            # Sister folder to the project root, not a child of it -- see
            # docstring above. base_dir.parent is the folder containing
            # MultiProtocolGateway itself.
            log_dir = base_dir.parent / log_dir
        log_file: str = cfg.get("logging", "log_file", fallback="MPG.log")

        rotation: str = cfg.get("logging", "rotation", fallback="weekly").lower()
        backup_count: int = cfg.getint("logging", "backup_count", fallback=4)
        # fallback specific weekday rotation on a Monday
        when: str = cfg.get("logging", "when", fallback="W0")
        interval: int = cfg.getint("logging", "interval", fallback=1)
        max_bytes: int = cfg.getint("logging", "max_bytes", fallback=100 * 1024 * 1024)

        log_dir.mkdir(parents=True, exist_ok=True)
        log_path: Path = log_dir / log_file

        # ---- Choose handler ----
        # Declared once as the common base class: the branches below assign
        # sibling subclasses of logging.Handler (StreamHandler,
        # RotatingFileHandler, TimedRotatingFileHandler), not subclasses of
        # each other, so `handler` can't be pinned to any single one of them.
        # Handler is all this variable actually needs — only
        # .setFormatter() (below) and root.addHandler() (further down) are
        # called on it, and both are declared on Handler itself.
        handler: logging.Handler
        if rotation == "weekly":
            handler = logging.handlers.TimedRotatingFileHandler(
                filename=log_path,
                when=when,
                interval=interval,
                backupCount=backup_count,
                utc=True,
                encoding="utf-8",
            )

        elif rotation == "daily":
            handler = logging.handlers.TimedRotatingFileHandler(
                filename=log_path,
                when="D",
                interval=1,
                backupCount=backup_count,
                utc=True,
                encoding="utf-8",
            )

        elif rotation == "size":
            handler = logging.handlers.RotatingFileHandler(
                filename=log_path,
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding="utf-8",
            )

        else:
            # Fallback: console only
            handler = logging.StreamHandler()

        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
        )
        handler.setFormatter(formatter)

        # ---- Root logger wiring ----
        root: logging.Logger = logging.getLogger()
        root.setLevel(level)
        root.handlers.clear()
        root.addHandler(handler)

        # Optional console logging
        if cfg.getboolean("logging", "console", fallback=False):
            console: logging.StreamHandler[TextIO] = logging.StreamHandler()
            console.setFormatter(formatter)
            root.addHandler(console)

        # Handler filters: screened-out records first, then credential redaction. Attached to the handlers (not
        # the loggers) so they also cover third-party libraries and queued WebServer records.
        install_noise_filters(root)
        install_redaction(root)
        register_config_secrets(cfg)

        for name in _QUIET_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)

        cls._initialized = True
        cls._log_path = log_path
        return log_path

    @classmethod
    def install_webserver_logging(cls) -> None:
        """
        Scheduling path: N/A — setup, runs once when the WebServer starts.

        Reroutes WebServer and Uvicorn logs into the central Gateway log.
        Uses a QueueListener to prevent Windows file-locking (IO) contention.

        A dedicated QueueHandler is attached to the ``classes.WebServer`` logger subtree and to each of the
        ``_INTERCEPTED_LOGGERS``; a QueueListener feeds the queued records into the root logger's handlers
        (file, console), so the handler filters see them too.  A QueueHandler + QueueListener pair is used so
        the uvicorn event-loop thread never blocks on file I/O (the listener drains on its own thread).
        Idempotent: a second call does nothing.
        """
        ws_logger: logging.Logger = logging.getLogger("classes.WebServer")

        # Idempotency check: don't re-install if QueueHandler is present
        if any(isinstance(h, logging.handlers.QueueHandler) for h in ws_logger.handlers):
            return

        # ── Identify Central Handlers ──────────────────────────────────────────
        root_handlers: list[logging.Handler] = logging.getLogger().handlers

        if not root_handlers:
            ws_logger.propagate = True
            return

        # ── Non-Blocking Queue Setup ───────────────────────────────────────────
        log_queue: queue.SimpleQueue[logging.LogRecord] = queue.SimpleQueue()
        queue_handler = logging.handlers.QueueHandler(log_queue)

        # Attach the filters to the queue_handler here
        # This guarantees they process records from ALL intercepted loggers. Signal-strength noise is dropped
        # before it is queued at all.
        queue_handler.addFilter(NoiseFilter())
        queue_handler.addFilter(UvicornInfoRenameFilter())

        # The listener picks up items from the queue and feeds them
        # into the existing root handlers (File, Console, etc.)
        listener = logging.handlers.QueueListener(
            log_queue,
            *root_handlers,
            respect_handler_level=True
        )
        listener.start()
        cls._queue_listener = listener

        # ── Configuration ──────────────────────────────────────────────────────
        ws_logger.addHandler(queue_handler)
        ws_logger.setLevel(logging.DEBUG)

        # Important: False prevents double-logging (Queue -> Root -> File)
        ws_logger.propagate = False

        # Redirect 3rd party libraries to use the same non-blocking queue
        for name in _INTERCEPTED_LOGGERS:
            logs: logging.Logger = logging.getLogger(name)
            # Remove any default handlers to ensure they only use our queue
            for hands in logs.handlers[:]:
                logs.removeHandler(hands)
            logs.addHandler(queue_handler)
            logs.propagate = False

        ws_logger.info("WebServer logging merged into central log via QueueListener.")

    @classmethod
    def stop_webserver_logging(cls) -> None:
        """Stop the WebServer's QueueListener (if one is running) after it has drained its queue."""
        listener: logging.handlers.QueueListener | None = cls._queue_listener
        if listener is not None:
            listener.stop()
            cls._queue_listener = None

    @classmethod
    def install_influxdb_alias(cls) -> None:
        """Attach ``InfluxDBLogAliaser`` to the ``urllib3.connectionpool`` logger (once), as the InfluxDB transport needs."""
        urllib_logger: logging.Logger = logging.getLogger("urllib3.connectionpool")
        if not any(isinstance(f, InfluxDBLogAliaser) for f in urllib_logger.filters):
            urllib_logger.addFilter(InfluxDBLogAliaser())

    @classmethod
    def reset(cls) -> None:
        """Forget that setup ran and stop any WebServer listener (used by tests)."""
        cls.stop_webserver_logging()
        cls._initialized = False
        cls._log_path = None
