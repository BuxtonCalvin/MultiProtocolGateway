"""Tests for classes.logmanager: secrets must not reach a log file, and ordinary lines must pass untouched."""

from __future__ import annotations

import configparser
import logging
import logging.handlers
import queue
import re
from collections.abc import Iterator
from importlib.machinery import ModuleSpec
from io import StringIO
from pathlib import Path
from typing import LiteralString

import pytest

from classes import logmanager as lr

# Deliberately fake values with the real shapes (a Telegram token is "<8-10 digits>:<35 characters>").
FAKE_TOKEN = "1234567890:AAFakeFakeFakeFakeFakeFakeFake12345"  # noqa: S105


@pytest.fixture(autouse=True)
def _no_registered_secrets() -> Iterator[None]:
    lr.clear_secrets()
    yield
    lr.clear_secrets()


@pytest.mark.parametrize(
    "line",
    [
        f'HTTP Request: POST https://api.telegram.org/bot{FAKE_TOKEN}/getMe "HTTP/1.1 200 OK"',
        f"Set Bot API URL: https://api.telegram.org/bot{FAKE_TOKEN}/$methodName",
        f"https://api.telegram.org/file/bot{FAKE_TOKEN}/photos/a.jpg",
        f"a bare token {FAKE_TOKEN} in the middle of text",
        "Authorization: Bearer abcdef1234567890ABCDEF.xyz",
        "headers={'Authorization': 'Bearer abcdef1234567890', 'Accept': 'x'}",
        "connect postgresql://postgres:s3cretPW@10.0.0.5:5431/solar",
        "POST body token=abc123def456&user=u1&message=hello",
        "settings {'password': 'hunter22222', 'host': 'h'}",
        '{"api_key": "k-12345678", "x": 1}',
        "mqtt connect password=pa55word! host=h",
    ],
)
def test_known_shapes_are_redacted(line: str) -> None:
    out: str = lr.redact(line)
    assert "<redacted>" in out
    for secret in (FAKE_TOKEN, FAKE_TOKEN.split(":")[1], "abcdef1234567890", "s3cretPW", "abc123def456", "hunter22222", "k-12345678", "pa55word!"):
        assert secret not in out


def test_telegram_url_keeps_its_shape_for_diagnosis() -> None:
    out: str = lr.redact(f"POST https://api.telegram.org/bot{FAKE_TOKEN}/sendMessage")
    assert out == "POST https://api.telegram.org/bot<redacted>/sendMessage"


@pytest.mark.parametrize(
    "line",
    [
        "Reconnect attempt 3 — waiting 7.93s...",
        "Wrote 2 points to InfluxDB (serial numbers: ,)",
        "token_count=5 tokens=none passwords_checked=0",
        "decoded PDU function_code(3 sub -1) -> ReadHoldingRegistersResponse(registers=[12340, 13878], status=1)",
        "Processing: 0x0 0x1 0x0 0x0 0x0 0x7 0x1 0x3 0x4 0x30 0x34 0x36 0x36",
        "2026-09-08 19:57:10,159 [WARNING] classes.transports.transport_base: [DISCONNECTED] transport.mqtt connection lost.",
        "Set Bot API URL: https://api.telegram.org/bot",
    ],
)
def test_ordinary_log_lines_are_untouched(line: str) -> None:
    assert lr.redact(line) == line


def test_registered_secret_is_replaced_in_any_format_and_short_values_are_ignored() -> None:
    lr.register_secret("Zx9-plain-secret")
    lr.register_secret("abc")  # too short to register safely
    assert lr.redact("value is Zx9-plain-secret!") == "value is <redacted>!"
    assert lr.redact("abc stays") == "abc stays"
    lr.register_secret("Zx9-plain-secret-and-more")
    assert lr.redact("Zx9-plain-secret-and-more") == "<redacted>"  # the longer secret is replaced as a whole


def test_config_secrets_are_registered_by_option_name() -> None:
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(
        "[messages]\ntelegram_bot_token = 99999999:NotARealTokenNotARealTokenNotAReal1\npushover_user_key = uUserKeyValue123456\n"
        "[mqtt]\npassword = my-broker-password\nhost = 10.0.0.1\nmax_tokens_free = 100000\n"
    )
    assert lr.register_config_secrets(cfg) == 3
    out: str = lr.redact("odd place: my-broker-password / uUserKeyValue123456 / host 10.0.0.1")
    assert out == "odd place: <redacted> / <redacted> / host 10.0.0.1"


# --------------------------------------------------------------------------- the filter on real handlers
def _logger_with_handler(name: str, stream_handler: logging.Handler) -> logging.Logger:
    logger: logging.Logger = logging.getLogger(name)
    logger.handlers.clear()
    logger.propagate = False
    logger.setLevel(logging.DEBUG)
    logger.addHandler(stream_handler)
    return logger


def test_filter_redacts_the_final_output_including_lazy_args_and_tracebacks(tmp_path: Path) -> None:
    path: Path = tmp_path / "t.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logger: logging.Logger = _logger_with_handler("redaction.test.file", handler)
    assert lr.install_redaction(logger) == 1
    assert lr.install_redaction(logger) == 0  # idempotent

    logger.info("request to %s failed", f"https://api.telegram.org/bot{FAKE_TOKEN}/getMe")
    failure: LiteralString = f"cannot reach https://api.telegram.org/bot{FAKE_TOKEN}/getMe"
    try:
        raise RuntimeError(failure)  # noqa: TRY301
    except RuntimeError:
        logger.exception("send failed")
    logger.info("plain line stays readable: %d items", 3)
    handler.close()

    text: str = path.read_text(encoding="utf-8")
    assert FAKE_TOKEN not in text and FAKE_TOKEN.split(":")[1] not in text
    assert "request to https://api.telegram.org/bot<redacted>/getMe failed" in text
    assert "RuntimeError: cannot reach https://api.telegram.org/bot<redacted>/getMe" in text
    assert "plain line stays readable: 3 items" in text


def test_filter_covers_records_that_pass_through_a_queue_listener(tmp_path: Path) -> None:
    """The web UI sends records through a QueueHandler/QueueListener into the root handlers (see WebServer.main)."""
    path: Path = tmp_path / "q.log"
    sink = logging.FileHandler(path, encoding="utf-8")
    sink.setFormatter(logging.Formatter("%(message)s"))
    sink.addFilter(lr.SecretRedactionFilter())
    q: queue.SimpleQueue[logging.LogRecord] = queue.SimpleQueue()
    listener = logging.handlers.QueueListener(q, sink)
    logger: logging.Logger = _logger_with_handler("redaction.test.queue", logging.handlers.QueueHandler(q))
    listener.start()
    try:
        logger.info("POST https://api.telegram.org/bot%s/getMe", FAKE_TOKEN)
        failure = f"token=abc123def456 {FAKE_TOKEN}"
        try:
            raise ValueError(failure)  # noqa: TRY301
        except ValueError:
            logger.exception("boom")
    finally:
        listener.stop()
        sink.close()
    text: str = path.read_text(encoding="utf-8")
    assert FAKE_TOKEN not in text and "abc123def456" not in text and "<redacted>" in text


def test_malformed_log_calls_do_not_break_logging(tmp_path: Path) -> None:
    handler = logging.FileHandler(tmp_path / "m.log", encoding="utf-8")
    logger: logging.Logger = _logger_with_handler("redaction.test.bad", handler)
    lr.install_redaction(logger)
    logger.info("too few args: %s %s", "only-one")  # logging prints its own error to stderr; it must not raise
    handler.close()


# --------------------------------------------------------------------------- tracebacks must stay intact
_BUGGY_MODULE = '''
def connect(password, token, host):
    resp = login(host=host, password=password, token=token)
    return resp


def login(host, password, token):
    {fetch_line}
'''

_PLAIN_FETCH = 'raise ConnectionError(f"login to {{host}} failed (token={{token}})")'
# A source line that contains a literal secret AND is the line that fails, so it appears in the traceback.
_LITERAL_FETCH = 'raise ConnectionError("POST https://api.telegram.org/bot{literal}/getMe failed")'


def _run_buggy_module(tmp_path: Path, logger_name: str, with_filter: bool, literal_in_source: bool = False) -> list[str]:
    """Log a real traceback (source lines included, so the module must be a file) and return the output lines."""
    import importlib.util
    import io

    path: Path = tmp_path / f"buggy_{logger_name}.py"
    fetch_line = (_LITERAL_FETCH if literal_in_source else _PLAIN_FETCH).format(literal=FAKE_TOKEN)
    path.write_text(_BUGGY_MODULE.format(fetch_line=fetch_line), encoding="utf-8")
    spec: ModuleSpec | None = importlib.util.spec_from_file_location(f"buggy_{logger_name}", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    stream = io.StringIO()
    handler: logging.StreamHandler[StringIO] = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    if with_filter:
        handler.addFilter(lr.SecretRedactionFilter())
    logger: logging.Logger = _logger_with_handler(f"redaction.tb.{logger_name}", handler)
    try:
        module.connect(password="hunter2hunter2", token="abc123def456ghi", host="h")  # noqa: S106
    except ConnectionError:
        logger.exception("send failed")
    return stream.getvalue().replace(str(path), "<module>").split("\n")


def test_traceback_is_kept_intact_and_only_the_secret_text_changes(tmp_path: Path) -> None:
    plain: list[str] = _run_buggy_module(tmp_path, "plain", with_filter=False)
    filtered: list[str] = _run_buggy_module(tmp_path, "filtered", with_filter=True)

    assert len(plain) == len(filtered)
    changed: list[tuple[str, str]] = [(a, b) for a, b in zip(plain, filtered, strict=True) if a != b]
    # Only the line that carries a secret differs: the exception message.
    assert changed == [("ConnectionError: login to h failed (token=abc123def456ghi)", "ConnectionError: login to h failed (token=<redacted>)")]
    # Frames, file/line headers, the exception type and the SOURCE LINES are all still there, verbatim.
    assert any(line.strip() == "resp = login(host=host, password=password, token=token)" for line in filtered)
    assert any('File "<module>", line' in line and "in connect" in line for line in filtered)
    assert filtered[0] == "[ERROR] send failed" and filtered[1] == "Traceback (most recent call last):"


def test_a_real_secret_shape_in_a_source_line_is_still_redacted(tmp_path: Path) -> None:
    filtered: list[str] = _run_buggy_module(tmp_path, "shape", with_filter=True, literal_in_source=True)
    text: str = "\n".join(filtered)
    assert FAKE_TOKEN not in text and FAKE_TOKEN.split(":")[1] not in text
    # the literal token in the code line is hidden, but the line itself is still in the traceback
    assert 'raise ConnectionError("POST https://api.telegram.org/bot<redacted>/getMe failed")' in text


def test_indented_dumps_outside_a_traceback_are_still_redacted() -> None:
    dump = 'settings:\n    "token": "abc123def456",\n    "host": "10.0.0.1",\n    "password": "hunter22222"'
    out: str = lr.redact(dump)
    assert "abc123def456" not in out and "hunter22222" not in out and '"host": "10.0.0.1"' in out


def test_frame_code_rule_ends_with_the_frame() -> None:
    text = (
        'Traceback (most recent call last):\n  File "/x/y.py", line 3, in f\n    login(password=password)\n'
        "ValueError: bad password=abc123def456 given"
    )
    out: str = lr.redact(text)
    assert "    login(password=password)" in out  # code line kept
    assert "ValueError: bad password=<redacted> given" in out  # the message after the frame is not code


# --------------------------------------------------------------------------- signal-strength noise is screened out
# The exact line reported from a real MPG.log (bleak's BlueZ backend, DEBUG).
RSSI_ONLY_SIGNAL: str = (
    "received D-Bus signal: org.freedesktop.DBus.Properties.PropertiesChanged (/org/bluez/hci0/dev_80_65_99_6F_7F_3A): "
    "['org.bluez.Device1', {'RSSI': <dbus_fast.signature.Variant ('n', -82)>}, []]"
)
RSSI_WITH_OTHER_CHANGE: str = (
    "received D-Bus signal: org.freedesktop.DBus.Properties.PropertiesChanged (/org/bluez/hci0/dev_80_65_99_6F_7F_3A): "
    "['org.bluez.Device1', {'RSSI': <dbus_fast.signature.Variant ('n', -82)>, "
    "'Connected': <dbus_fast.signature.Variant ('b', True)>}, []]"
)
CONNECTED_ONLY_SIGNAL: str = (
    "received D-Bus signal: org.freedesktop.DBus.Properties.PropertiesChanged (/org/bluez/hci0/dev_80_65_99_6F_7F_3A): "
    "['org.bluez.Device1', {'Connected': <dbus_fast.signature.Variant ('b', True)>}, []]"
)


def _record(message: str, *args: object, name: str = "bleak.backends.bluezdbus.manager") -> logging.LogRecord:
    return logging.LogRecord(name, logging.DEBUG, __file__, 1, message, args or None, None)


def test_rssi_only_signal_is_dropped() -> None:
    assert lr.NoiseFilter().filter(_record(RSSI_ONLY_SIGNAL)) is False


def test_rssi_signal_is_dropped_when_it_arrives_as_a_lazy_argument() -> None:
    assert lr.NoiseFilter().filter(_record("received D-Bus signal: %s", RSSI_ONLY_SIGNAL[len("received D-Bus signal: "):])) is False


@pytest.mark.parametrize(
    "message",
    [
        RSSI_WITH_OTHER_CHANGE,
        CONNECTED_ONLY_SIGNAL,
        "RSSI -82 dBm for the Eg4 battery",
        "Reconnect attempt 3 — waiting 7.93s...",
    ],
)
def test_other_signals_and_ordinary_lines_are_kept(message: str) -> None:
    assert lr.NoiseFilter().filter(_record(message)) is True


def test_malformed_log_call_is_kept_not_raised() -> None:
    assert lr.NoiseFilter().filter(_record("too few args: %s %s", "only-one")) is True


def test_noise_filter_keeps_rssi_lines_out_of_the_written_log(tmp_path: Path) -> None:
    path: Path = tmp_path / "n.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
    logger: logging.Logger = _logger_with_handler("noise.test.file", handler)
    assert lr.install_noise_filters(logger) == 1
    assert lr.install_noise_filters(logger) == 0  # idempotent
    lr.install_redaction(logger)
    logger.debug(RSSI_ONLY_SIGNAL)
    logger.debug(CONNECTED_ONLY_SIGNAL)
    handler.close()
    text: str = path.read_text(encoding="utf-8")
    assert "'RSSI'" not in text
    assert "'Connected'" in text


def test_noise_filter_runs_before_redaction() -> None:
    handler = logging.StreamHandler(StringIO())
    logger: logging.Logger = _logger_with_handler("noise.test.order", handler)
    lr.install_redaction(logger)
    lr.install_noise_filters(logger)
    assert isinstance(handler.filters[0], lr.NoiseFilter)


def test_rssi_lines_are_dropped_for_records_that_pass_through_a_queue_listener(tmp_path: Path) -> None:
    path: Path = tmp_path / "nq.log"
    sink = logging.FileHandler(path, encoding="utf-8")
    sink.setFormatter(logging.Formatter("%(message)s"))
    sink.addFilter(lr.NoiseFilter())
    q: queue.SimpleQueue[logging.LogRecord] = queue.SimpleQueue()
    listener = logging.handlers.QueueListener(q, sink)
    logger: logging.Logger = _logger_with_handler("noise.test.queue", logging.handlers.QueueHandler(q))
    listener.start()
    try:
        logger.debug(RSSI_ONLY_SIGNAL)
        logger.debug("kept line")
    finally:
        listener.stop()
        sink.close()
    assert path.read_text(encoding="utf-8").strip() == "kept line"


# --------------------------------------------------------------------------- logger-renaming filters
def test_uvicorn_info_records_are_renamed_but_other_levels_are_not() -> None:
    info = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, "Started server process", None, None)
    warning = logging.LogRecord("uvicorn.error", logging.WARNING, __file__, 1, "slow", None, None)
    rename = lr.UvicornInfoRenameFilter()
    assert rename.filter(info) is True and info.name == "uvicorn.info"
    assert rename.filter(warning) is True and warning.name == "uvicorn.error"


def test_influxdb_alias_renames_urllib3_records_and_is_installed_once() -> None:
    urllib_logger: logging.Logger = logging.getLogger("urllib3.connectionpool")
    before = list(urllib_logger.filters)  # typeshed's filter type is private, so let it be inferred
    try:
        urllib_logger.filters.clear()
        lr.LogManager.install_influxdb_alias()
        lr.LogManager.install_influxdb_alias()
        assert sum(isinstance(f, lr.InfluxDBLogAliaser) for f in urllib_logger.filters) == 1
        record = logging.LogRecord("urllib3.connectionpool", logging.DEBUG, __file__, 1, "Starting new HTTP connection", None, None)
        assert lr.InfluxDBLogAliaser().filter(record) is True
        assert record.name == "influxdb.connectionpool"
    finally:
        urllib_logger.filters[:] = before


# --------------------------------------------------------------------------- LogManager.setup / WebServer logging
@pytest.fixture
def clean_logging() -> Iterator[None]:
    """Give a test the real root logger and restore its handlers, level and the quiet loggers afterward."""
    root: logging.Logger = logging.getLogger()
    saved_handlers: list[logging.Handler] = list(root.handlers)
    saved_level: int = root.level
    saved_levels: dict[str, int] = {name: logging.getLogger(name).level for name in lr._QUIET_LOGGERS}  # pyright: ignore[reportPrivateUsage]
    lr.LogManager.reset()
    yield
    lr.LogManager.reset()
    for handler in root.handlers:
        if handler not in saved_handlers:
            handler.close()
    root.handlers[:] = saved_handlers
    root.setLevel(saved_level)
    for name, level in saved_levels.items():
        logging.getLogger(name).setLevel(level)


def _config(tmp_path: Path, extra: str = "") -> configparser.ConfigParser:
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(f"[general]\n[logging]\nlog_dir = {tmp_path / 'logs'}\nlog_file = t.log\nlevel = DEBUG\n{extra}")
    return cfg


@pytest.mark.parametrize(
    ("rotation", "expected"),
    [
        ("weekly", logging.handlers.TimedRotatingFileHandler),
        ("daily", logging.handlers.TimedRotatingFileHandler),
        ("size", logging.handlers.RotatingFileHandler),
    ],
)
def test_setup_builds_the_configured_handler_and_returns_the_log_path(
    clean_logging: None, tmp_path: Path, rotation: str, expected: type[logging.Handler]
) -> None:
    path: Path = lr.LogManager.setup(_config(tmp_path, f"rotation = {rotation}\n"), tmp_path)
    root: logging.Logger = logging.getLogger()
    assert path == tmp_path / "logs" / "t.log"
    assert len(root.handlers) == 1 and isinstance(root.handlers[0], expected)
    assert root.level == logging.DEBUG


def test_setup_unknown_rotation_falls_back_to_a_stream_handler_and_console_adds_a_second(clean_logging: None, tmp_path: Path) -> None:
    lr.LogManager.setup(_config(tmp_path, "rotation = nonsense\nconsole = true\n"), tmp_path)
    handlers: list[logging.Handler] = logging.getLogger().handlers
    assert len(handlers) == 2 and all(isinstance(h, logging.StreamHandler) for h in handlers)


def test_setup_relative_log_dir_is_a_sister_folder_of_the_project(clean_logging: None, tmp_path: Path) -> None:
    project: Path = tmp_path / "MultiProtocolGateway"
    project.mkdir()
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string("[logging]\nlog_dir = logs\nlog_file = rel.log\n")
    assert lr.LogManager.setup(cfg, project) == tmp_path / "logs" / "rel.log"


def test_setup_is_idempotent(clean_logging: None, tmp_path: Path) -> None:
    first: Path = lr.LogManager.setup(_config(tmp_path), tmp_path)
    second: Path = lr.LogManager.setup(_config(tmp_path, "rotation = size\n"), tmp_path)
    assert first == second
    assert len(logging.getLogger().handlers) == 1
    assert isinstance(logging.getLogger().handlers[0], logging.handlers.TimedRotatingFileHandler)


def test_setup_screens_rssi_redacts_secrets_and_quiets_third_party_loggers(clean_logging: None, tmp_path: Path) -> None:
    cfg: configparser.ConfigParser = _config(tmp_path)
    cfg.read_string("[mqtt]\npassword = my-broker-password\n")
    path: Path = lr.LogManager.setup(cfg, tmp_path)
    logging.getLogger("bleak.backends.bluezdbus.manager").debug(RSSI_ONLY_SIGNAL)
    logging.getLogger("bleak.backends.bluezdbus.manager").debug(CONNECTED_ONLY_SIGNAL)
    logging.getLogger("mpg.test").info("login with my-broker-password failed")
    logging.getLogger("httpx").info("HTTP Request: POST https://api.telegram.org/bot%s/getMe", FAKE_TOKEN)
    for handler in logging.getLogger().handlers:
        handler.flush()
    text: str = path.read_text(encoding="utf-8")
    assert "'RSSI'" not in text and "'Connected'" in text
    assert "my-broker-password" not in text and "login with <redacted> failed" in text
    assert "HTTP Request" not in text  # httpx is capped at WARNING
    assert logging.getLogger("watchdog").level == logging.WARNING


def test_webserver_logging_merges_third_party_records_into_the_central_log(clean_logging: None, tmp_path: Path) -> None:
    ws_logger: logging.Logger = logging.getLogger("classes.WebServer")
    names: tuple[str, ...] = ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi", "alembic", "sqlalchemy.engine", "bleak")
    saved: dict[str, tuple[list[logging.Handler], bool]] = {n: (list(logging.getLogger(n).handlers), logging.getLogger(n).propagate) for n in names}
    saved_ws: tuple[list[logging.Handler], bool, int] = (list(ws_logger.handlers), ws_logger.propagate, ws_logger.level)
    try:
        path: Path = lr.LogManager.setup(_config(tmp_path), tmp_path)
        lr.LogManager.install_webserver_logging()
        queue_handlers: list[logging.Handler] = [h for h in ws_logger.handlers if isinstance(h, logging.handlers.QueueHandler)]
        assert len(queue_handlers) == 1
        lr.LogManager.install_webserver_logging()  # idempotent
        assert len([h for h in ws_logger.handlers if isinstance(h, logging.handlers.QueueHandler)]) == 1

        logging.getLogger("bleak").setLevel(logging.DEBUG)
        logging.getLogger("bleak.backends.bluezdbus.manager").debug(RSSI_ONLY_SIGNAL)
        logging.getLogger("uvicorn.error").info("Started server process")
        logging.getLogger("fastapi").warning("token=abc123def456 leaked")
        lr.LogManager.stop_webserver_logging()  # drains the queue
        for handler in logging.getLogger().handlers:
            handler.flush()
        text: str = path.read_text(encoding="utf-8")
        assert "'RSSI'" not in text
        assert "uvicorn.info: Started server process" in text
        assert "abc123def456" not in text and "token=<redacted> leaked" in text
    finally:
        lr.LogManager.stop_webserver_logging()
        for n, (handlers, propagate) in saved.items():
            logging.getLogger(n).handlers[:] = handlers
            logging.getLogger(n).propagate = propagate
        ws_logger.handlers[:] = saved_ws[0]
        ws_logger.propagate = saved_ws[1]
        ws_logger.setLevel(saved_ws[2])


def test_webserver_logging_without_central_handlers_just_propagates(clean_logging: None) -> None:
    ws_logger: logging.Logger = logging.getLogger("classes.WebServer")
    saved: tuple[list[logging.Handler], bool] = (list(ws_logger.handlers), ws_logger.propagate)
    root: logging.Logger = logging.getLogger()
    root.handlers.clear()
    try:
        ws_logger.handlers.clear()
        ws_logger.propagate = False
        lr.LogManager.install_webserver_logging()
        assert ws_logger.propagate is True
        assert lr.LogManager._queue_listener is None  # pyright: ignore[reportPrivateUsage]
    finally:
        ws_logger.handlers[:] = saved[0]
        ws_logger.propagate = saved[1]


# --------------------------------------------------------------------------- NoiseRule / NoiseFilter rule table
_TEST_RULE: lr.NoiseRule = lr.NoiseRule(
    description="test rule",
    needle="Polling",
    pattern=re.compile(r"^Polling \d+ registers"),
    logger_prefix="mpg.transport",
)


def test_noise_rule_requires_prefix_needle_and_pattern_to_all_match() -> None:
    assert _TEST_RULE.matches("mpg.transport.modbus", "Polling 12 registers from 0x10") is True
    assert _TEST_RULE.matches("other.logger", "Polling 12 registers from 0x10") is False  # wrong logger
    assert _TEST_RULE.matches("mpg.transport.modbus", "Polling stopped") is False  # needle only
    assert _TEST_RULE.matches("mpg.transport.modbus", "12 registers, no Polling prefix") is False  # needle, no pattern


def test_noise_rule_without_a_prefix_matches_every_logger() -> None:
    rule: lr.NoiseRule = lr.NoiseRule(description="any", needle="spam", pattern=re.compile(r"spam$"))
    assert rule.matches("a.b.c", "just spam") is True


def test_noise_filter_uses_the_rules_it_is_given() -> None:
    noise: lr.NoiseFilter = lr.NoiseFilter((_TEST_RULE,))
    assert noise.filter(_record("Polling 3 registers from 0x01", name="mpg.transport.modbus")) is False
    assert noise.filter(_record(RSSI_ONLY_SIGNAL)) is True  # not one of this filter's rules


def test_default_rules_are_documented() -> None:
    assert lr._NOISE_RULES and all(rule.description for rule in lr._NOISE_RULES)  # pyright: ignore[reportPrivateUsage]
