# Description: classes/timescale_scale_conversion.py — detects a protocol-map unit/scale change that no longer matches the
#              data already stored in TimescaleDB, keeps writes consistent until the admin converts, and runs the conversion.
# File: timescale_scale_conversion.py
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

"""
classes/timescale_scale_conversion.py

Why this exists
---------------
A protocol map can change the *scale* of a register (for example the EG4 ``*_all`` energy counters going from
unit ``1kWh`` to ``0.1kWh``).  The raw register value is the same, but the value MPG now publishes is 10x smaller
and has a decimal digit.  A wide-table column created under the old map is a BIGINT holding the old representation
(``12345``), so after the map changes:

* new values (``1234.5``) would be truncated into the BIGINT column, and
* even if the column were widened to DOUBLE PRECISION, old rows (``12345.0``) and new rows (``1234.5``) would
  describe the same quantity at two different scales inside one column.

Which maps this applies to
--------------------------
Only maps this project ships and has documented.  ``protocols/scale_history.json`` is the allow-list: it names each protocol and
metric whose scale the project changed, with the old (``from``) and new (``to``) scale.  A custom map, a shipped map copied to
another name, or any map that is not in the repository is NEVER detected, nagged about or converted: keeping the field structure of
the map you chose is the owner's decision.  Detection also requires the documented transition (stored scale == ``from``, map now
declares ``to``); a map declaring any other scale is left alone.

What it does
------------
``metric_catalog.unit_mod`` already records the scale each column was created with.  For an allow-listed metric this module
compares it with the scale the loaded protocol map now declares and, on the documented change where the column would have to be
widened from an integer to a float type:

1. leaves the column, the catalog row and the old ``unit_mod`` exactly as they are ("compat mode"),
2. makes the write path convert new values back into the stored (old) representation, so the series stays
   consistent and nothing is truncated or rejected,
3. records a pending conversion (persisted in the ``scale_conversion_state`` table so the decision survives restarts),
4. lets the admin run a one-time conversion that divides the history by the factor, retypes the column to
   DOUBLE PRECISION, rebuilds the rollups and writes the new ``unit_mod`` in the same transaction.

Narrow-only protocols (more than 160 metrics, e.g. an unmasked EG4 18kpv) have no wide table and NO ``metric_catalog`` rows, but
their history sits in ``device_metrics_narrow`` at the same old scale, so they need the same treatment.  They get their own record,
``narrow_scale_registry (protocol_name, metric_name, unit_mod)``, written the first time MPG sees an allow-listed protocol.  A metric
with no record yet is baselined at the scale the map declares NOW, unless the allow-list says it used to have the old scale AND the
narrow table already holds data for it, in which case the history is assumed to be at the old scale.
The conversion for such a protocol only rescales narrow rows (no column type changes, no wide rollups), and the registry's
``unit_mod`` plays the role the catalog's plays for wide tables.

Because the catalog's (or registry's) ``unit_mod`` is both the detector and the marker, the conversion cannot be applied twice:
once ``unit_mod`` matches the map, nothing is detected any more and compat mode switches itself off.

States (``scale_conversion_state.status``)
------------------------------------------
``pending``   detected, the admin has not answered yet            -> persistent banner + modal
``deferred``  the admin answered "No" (or a run failed/interrupted) -> menu item under "Timescale DB"
``running``   a conversion is executing in the background          -> progress shown (modal / tool page)
``done``      converted without errors                             -> nothing shown, menu item removed
"""
# pyright: strict

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, cast

from sqlalchemy import text
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from classes.transports.timescaledb import (
        HyperTableManager,
        RollupManager,
        timescaledb,
    )

_log: logging.Logger = logging.getLogger(__name__)

# --- statuses ----------------------------------------------------------------------------------------------------
PENDING: str = "pending"
DEFERRED: str = "deferred"
RUNNING: str = "running"
DONE: str = "done"
ACTIVE_STATUSES: tuple[str, ...] = (PENDING, DEFERRED, RUNNING)

# Rough throughput used ONLY for the "how long will this take" text shown before the admin chooses.  Once the run
# starts the thermometer reports real progress and a measured ETA.  Tune from field reports.
_EST_EXPANSION_FACTOR: float = 8.0          # compressed bytes -> bytes after decompression (typical for wide tables)
_EST_BYTES_PER_SECOND_FAST: float = 60e5    # optimistic rewrite rate (SSD)
_EST_BYTES_PER_SECOND_SLOW: float = 15e5    # pessimistic rewrite rate (SD card / network disk)
_EST_FIXED_OVERHEAD_S: int = 90             # job pause, rollup drop/recreate, locks

_NUMERIC_EPSILON: float = 1e-9


# --- pure helpers (unit-tested without a database) ------------------------------------------------------------------
def scale_factor(old_unit: float, new_unit: float) -> Decimal:
    """
    legacy_value = new_value * factor.  1kWh -> 0.1kWh gives 10.

    Rounded to 9 places and returned as Decimal so ``1.0 / 0.1`` style float artifacts never reach stored data.
    """
    if not new_unit:
        raise ValueError("new unit scale must be non-zero")
    return Decimal(str(round(old_unit / new_unit, 9))).normalize()


def scales_differ(old_unit: float | None, new_unit: float | None) -> bool:
    """True when both scales are known and differ by more than float noise.  Unknown (NULL) scales never count."""
    if old_unit is None or new_unit is None:
        return False
    return abs(float(old_unit) - float(new_unit)) > _NUMERIC_EPSILON * max(1.0, abs(float(old_unit)))


def to_legacy_representation(value: Any, factor: Decimal, integral: bool = True) -> Any:
    """
    Convert a value published under the NEW scale into the representation the (still legacy) storage holds.

    Only int/float values are converted (bool and text pass through untouched).  ``integral=True`` (an integer wide column)
    returns a whole number: ``1234.5 * 10 -> 12345``.  ``integral=False`` (the float ``metric_value`` of a narrow-only
    protocol) keeps the exact product as a float so a legacy scale such as 0.1 -> 0.01 is not rounded away.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    product: Decimal = Decimal(str(value)) * factor
    return int(product.to_integral_value()) if integral else float(product)


def plan_narrow_scales(
    current: dict[str, float],
    recorded: dict[str, float],
    history: dict[str, ScaleChange],
    has_data: Callable[[str], bool],
) -> tuple[dict[str, float], dict[str, tuple[float, float]]]:
    """
    Decide, for one narrow-only protocol, what to record and what is pending conversion.  Pure: all I/O is injected.

    current   metric -> unit scale the loaded map declares now
    recorded  metric -> scale stored in narrow_scale_registry
    history   metric -> the documented change (protocols/scale_history.json).  ONLY these metrics are ever considered: a metric
              that is not listed, or a protocol that is not listed at all, belongs to a map this project does not know about
              and is never touched.
    has_data  metric -> True when the narrow table already holds rows for it (only asked when needed)

    Returns (to_record, pending): ``to_record`` are metrics to insert into the registry (never an overwrite); ``pending`` maps a
    metric to (old_unit, new_unit) when its stored history is at the documented old scale and the map now declares the documented
    new one.  A map that declares any OTHER scale is the owner's own choice and is left alone.
    """
    to_record: dict[str, float] = {}
    pending: dict[str, tuple[float, float]] = {}
    for metric, change in history.items():
        new_unit: float | None = current.get(metric)
        if new_unit is None:
            continue
        declares_new: bool = not scales_differ(new_unit, change.new_unit)
        declares_old: bool = not scales_differ(new_unit, change.old_unit)
        if not declares_new and not declares_old:
            continue                                        # the owner's own scale: not this project's change to make
        recorded_unit: float | None = recorded.get(metric)
        if recorded_unit is None:
            if declares_new and has_data(metric):
                to_record[metric] = change.old_unit         # the stored history is at the OLD scale: remember the truth
                pending[metric] = (change.old_unit, new_unit)
            else:
                to_record[metric] = new_unit                # first sight, or nothing stored yet: baseline at today's scale
        elif declares_new and not scales_differ(recorded_unit, change.old_unit):
            pending[metric] = (recorded_unit, new_unit)
    return to_record, pending


def load_scale_history(path: Path | None = None) -> dict[str, dict[str, ScaleChange]]:
    """
    protocols/scale_history.json: the allow-list of map changes this project has made and can convert for.

        {"eg4_18kpv": {"epv1_all": {"from": 1.0, "to": 0.1}, ...}}

    A protocol or metric that is NOT listed is never detected, nagged about or converted: a custom map, a copy of a shipped map
    under another name, or any map that is not in the repository is the owner's choice and is left exactly as it is.  An entry
    applies only to the documented transition (stored scale ``from``, map now declares ``to``).  Missing or malformed files and
    entries are ignored, which simply means nothing is recognized.
    """
    target: Path = path or Path(__file__).resolve().parents[1] / "protocols" / "scale_history.json"
    try:
        raw: object = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as exc:
        _log.warning("Ignoring unreadable %s: %s", target, exc)
        return {}
    out: dict[str, dict[str, ScaleChange]] = {}
    if isinstance(raw, dict):
        for protocol, metrics in cast("dict[object, object]", raw).items():
            if not isinstance(metrics, dict):
                continue
            changes: dict[str, ScaleChange] = {}
            for metric, entry in cast("dict[object, object]", metrics).items():
                if not isinstance(entry, dict):
                    continue
                spec: dict[object, object] = cast("dict[object, object]", entry)
                old: object = spec.get("from")
                new: object = spec.get("to")
                if (isinstance(old, (int, float)) and not isinstance(old, bool)
                        and isinstance(new, (int, float)) and not isinstance(new, bool) and new != 0):
                    changes[str(metric)] = ScaleChange(float(old), float(new))
            out[str(protocol)] = changes
    return out


def estimate_seconds(total_bytes: int) -> tuple[int, int]:
    """(low, high) estimate in seconds for converting ``total_bytes`` of compressed on-disk data.  Deliberately rough."""
    expanded: float = max(total_bytes, 0) * _EST_EXPANSION_FACTOR
    low: int = int(_EST_FIXED_OVERHEAD_S + expanded / _EST_BYTES_PER_SECOND_FAST)
    high: int = int(_EST_FIXED_OVERHEAD_S + expanded / _EST_BYTES_PER_SECOND_SLOW)
    return low, max(high, low)


def humanize_bytes(n: int) -> str:
    """'4.2 GB' — for the temporary-disk-space hint."""
    size: float = float(max(n, 0))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" or size >= 100 else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def humanize_duration(seconds: int) -> str:
    """'about 4 minutes', 'about 1 hour 20 minutes' — coarse on purpose."""
    if seconds < 90:
        return "about a minute"
    minutes: int = int(round(seconds / 60))
    if minutes < 60:
        return f"about {minutes} minutes"
    hours: int
    rem: int
    hours, rem = divmod(minutes, 60)
    rem = int(round(rem / 5.0) * 5)
    if rem >= 60:
        hours, rem = hours + 1, 0
    hour_txt: str = f"{hours} hour" + ("" if hours == 1 else "s")
    return f"about {hour_txt}" + (f" {rem} minutes" if rem else "")


# --- data holders ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ScaleChange:
    """One documented map change: the stored scale (``old_unit``) and the scale the shipped map now declares (``new_unit``)."""
    old_unit: float
    new_unit: float


@dataclass
class ConversionColumn:
    metric_name: str
    column: str                    # wide column name; for a narrow-only protocol the metric name itself (its narrow metric_name)
    old_unit: float
    new_unit: float
    physical_type: str | None      # None for a narrow-only protocol: no column, nothing to retype
    factor: Decimal


@dataclass
class ConversionItem:
    """Everything detected for one protocol.  ``wide_table_name`` is None for a narrow-only protocol."""
    protocol_name: str
    wide_table_name: str | None
    columns: dict[str, ConversionColumn] = field(default_factory=lambda: {})  # keyed by wide column name / narrow metric_name


@dataclass
class ProgressState:
    running: bool = False
    finished: bool = False
    ok: bool | None = None
    error: str | None = None
    phase: str = ""
    percent: float = 0.0
    started_at: float = 0.0
    finished_at: float = 0.0
    protocol_name: str = ""
    protocols_done: int = 0
    protocols_total: int = 0
    chunks_done: int = 0
    chunks_total: int = 0
    last_warning: str | None = None

    def snapshot(self) -> dict[str, Any]:
        now: float = time.time()
        elapsed: float = ((self.finished_at or now) - self.started_at) if self.started_at else 0.0
        eta: float | None = None
        if self.running and self.percent >= 3.0 and elapsed > 5:
            eta = elapsed * (100.0 - self.percent) / self.percent
        return {
            "running": self.running, "finished": self.finished, "ok": self.ok, "error": self.error,
            "phase": self.phase, "percent": round(self.percent, 1), "elapsed_s": int(elapsed),
            "eta_s": None if eta is None else int(eta), "protocol_name": self.protocol_name,
            "protocols_done": self.protocols_done, "protocols_total": self.protocols_total,
            "chunks_done": self.chunks_done, "chunks_total": self.chunks_total, "warning": self.last_warning,
        }


# ------------------------------------------------------------------------------------------------------------------
class ScaleConversionManager:
    """
    Owned by one ``timescaledb`` bridge instance (``bridge.scale_conversion``).

    Thread model: detection runs on the bridge's schema-setup thread; the engine runs on its own daemon thread started by
    ``start()``; and the web server reads ``snapshot()``/``progress()``.  All shared state is guarded by ``self._lock``.
    The only push notifications are one reminder per protocol per process start and one when a run finishes; nothing repeats on a timer.
    """

    DDL: str = """
        CREATE TABLE IF NOT EXISTS scale_conversion_state (
            protocol_name    text PRIMARY KEY,
            status           text NOT NULL,
            column_count     integer NOT NULL DEFAULT 0,
            detected_at      timestamptz,
            decided_at       timestamptz,
            started_at       timestamptz,
            finished_at      timestamptz,
            last_error       text
        )
    """

    REGISTRY_DDL: str = """
        CREATE TABLE IF NOT EXISTS narrow_scale_registry (
            protocol_name text NOT NULL,
            metric_name   text NOT NULL,
            unit_mod      double precision NOT NULL,
            recorded_at   timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (protocol_name, metric_name)
        )
    """

    def __init__(self, bridge: "timescaledb") -> None:
        self._bridge: "timescaledb" = bridge
        self._lock: threading.RLock = threading.RLock()
        self._items: dict[str, ConversionItem] = {}          # protocol_name -> detected columns
        self._status: dict[str, str] = {}                     # protocol_name -> status (mirrors the table)
        self._last_error: dict[str, str] = {}
        self._progress: ProgressState = ProgressState()
        self._thread: threading.Thread | None = None
        self._reminded: set[str] = set()                      # protocols already announced by push notification in this process
        self._table_ready: bool = False
        self._estimate: dict[str, Any] | None = None          # cached size estimate; refreshed off-thread, never during a page render
        self._estimate_busy: bool = False
        self._history: dict[str, dict[str, ScaleChange]] | None = None   # protocols/scale_history.json, loaded lazily
        # {protocol_name: {clean_column: Decimal factor}} — read by the write path on every flush; replaced, never mutated in place.
        self.legacy_factors: dict[str, dict[str, Decimal]] = {}

    # ------------------------------------------------------------------ detection (called from _ensure_columns_for_metrics)
    def begin_detection(self, protocol_name: str) -> None:
        """Forget what the previous pass found for this protocol; the pass that follows re-adds what is still pending."""
        with self._lock:
            self._items.pop(protocol_name, None)

    def record_column(self, protocol_name: str, wide_table_name: str | None, metric_name: str, column: str,
                      old_unit: float, new_unit: float, physical_type: str | None) -> Decimal:
        """Register one column as pending conversion and return the legacy factor the writer must apply."""
        factor: Decimal = scale_factor(old_unit, new_unit)
        with self._lock:
            item: ConversionItem = self._items.setdefault(protocol_name, ConversionItem(protocol_name, wide_table_name))
            item.columns[column] = ConversionColumn(metric_name, column, old_unit, new_unit, physical_type, factor)
        return factor

    def check_narrow_only(self, protocol_name: str, metric_units: dict[str, float]) -> None:
        """
        Detection for a narrow-only protocol (no wide table, no metric_catalog rows).  Called from the bridge's schema registration
        with {metric_name: unit scale the loaded map declares} for the NUMERIC metrics.

        Only metrics that protocols/scale_history.json lists for this protocol are ever considered.  A protocol that is not listed
        (a custom map, a copy under another name, anything not in the repository) returns immediately: nothing is read from or
        written to the database, nothing is recorded, and nothing is ever offered for conversion.

        For a listed protocol it compares with narrow_scale_registry (see the module docstring), baselines the listed metrics it has
        never seen, and registers whatever is pending exactly like the wide path does.  Never raises: a failure here must not stop
        ingestion (it is logged, and compat mode is simply not engaged).
        """
        self.begin_detection(protocol_name)
        history: dict[str, ScaleChange] = self._scale_history().get(protocol_name, {})
        if not history:
            self.publish_factors(protocol_name)
            return
        pending: dict[str, tuple[float, float]] = {}
        try:
            self._ensure_table()
            with self._bridge.SessionFactory() as session:
                pid: Any = session.execute(text("SELECT protocol_id FROM protocol_registry WHERE protocol_name = :p"),
                                           {"p": protocol_name}).scalar()
                recorded: dict[str, float] = {
                    r[0]: float(r[1]) for r in session.execute(
                        text("SELECT metric_name, unit_mod FROM narrow_scale_registry WHERE protocol_name = :p"), {"p": protocol_name})
                }

                def has_data(metric: str) -> bool:
                    if pid is None:
                        return False
                    return session.execute(text(
                        "SELECT 1 FROM device_metrics_narrow n JOIN device_info d ON d.device_info_id = n.device_info_id "
                        "WHERE d.protocol_id = :pid AND n.metric_name = :m LIMIT 1"), {"pid": pid, "m": metric}).first() is not None

                to_record: dict[str, float]
                to_record, pending = plan_narrow_scales(metric_units, recorded, history, has_data)
                if to_record:
                    session.execute(
                        text("INSERT INTO narrow_scale_registry (protocol_name, metric_name, unit_mod) VALUES (:p, :m, :u) "
                             "ON CONFLICT (protocol_name, metric_name) DO NOTHING"),
                        [{"p": protocol_name, "m": m, "u": u} for m, u in to_record.items()])
                session.commit()
        except Exception as exc:
            _log.error("Scale check for narrow-only protocol '%s' failed (%s); new readings are written at the scale the map declares.",
                       protocol_name, exc)
            self.publish_factors(protocol_name)
            return
        for metric, (old_unit, new_unit) in pending.items():
            self.record_column(protocol_name, None, metric, metric, old_unit, new_unit, None)
        self.finish_detection(protocol_name)

    def _scale_history(self) -> dict[str, dict[str, ScaleChange]]:
        """protocols/scale_history.json, read once.  The allow-list of changes this project recognizes."""
        if self._history is None:
            self._history = load_scale_history()
        return self._history

    def recognized_old_unit(self, protocol_name: str, metric_name: str, stored_unit: float | None, new_unit: float | None) -> float | None:
        """
        Wide-table gate.  Returns the scale the column's history is stored at when this is a change the project recognizes, else None.

        Recognized means: the protocol and metric are listed in protocols/scale_history.json, the map now declares the documented
        new scale, and the stored scale is the documented old one (a catalog that never recorded a scale counts as the old one).
        Everything else, including a custom map or any other unit change, returns None and is left to behave exactly as it always has.
        """
        change: ScaleChange | None = self._scale_history().get(protocol_name, {}).get(metric_name)
        if change is None or new_unit is None or scales_differ(new_unit, change.new_unit):
            return None
        if stored_unit is not None and scales_differ(stored_unit, change.old_unit):
            return None
        return change.old_unit

    def publish_factors(self, protocol_name: str) -> None:
        """Swap in the write-path factor table for this protocol (atomic dict replacement)."""
        with self._lock:
            item: ConversionItem | None = self._items.get(protocol_name)
            new_map: dict[str, Decimal] = {c: col.factor for c, col in item.columns.items()} if item else {}
            factors: dict[str, dict[str, Decimal]] = dict(self.legacy_factors)
            if new_map:
                factors[protocol_name] = new_map
            else:
                factors.pop(protocol_name, None)
            self.legacy_factors = factors

    def finish_detection(self, protocol_name: str) -> None:
        """
        Called after the schema transaction committed.  Persists/loads the decision, logs loudly and sends this process's one
        reminder for the protocol.
        """
        self.publish_factors(protocol_name)
        with self._lock:
            item: ConversionItem | None = self._items.get(protocol_name)
        if item is None or not item.columns:
            # Nothing pending (e.g. just converted).  Leave 'done' rows alone, retire stale active ones.
            return
        try:
            self._ensure_table()
            status: str = self._upsert_detected(protocol_name, len(item.columns))
        except Exception as exc:  # the DB write must never stop ingestion
            _log.error("Could not persist scale-conversion state for '%s': %s", protocol_name, exc)
            status = PENDING
        with self._lock:
            self._status[protocol_name] = status
        sample: str = ", ".join(sorted(item.columns)[:6]) + (" …" if len(item.columns) > 6 else "")
        factor: Decimal = next(iter(item.columns.values())).factor
        _log.warning(
            "SCALE CHANGE DETECTED for protocol '%s': %d column(s) were stored under an older unit scale (e.g. %s). "
            "New values are being converted back to the stored scale (x%s) so the data stays consistent. "
            "Open the MPG web UI to run the one-time data conversion.",
            protocol_name, len(item.columns), sample, format(factor, "f"),
        )
        self.refresh_estimate()
        self._send_startup_reminder(protocol_name)

    # ------------------------------------------------------------------ persistence
    def _ensure_table(self) -> None:
        if self._table_ready:
            return
        with self._bridge.SessionFactory() as session:
            session.execute(text(self.DDL))
            session.execute(text(self.REGISTRY_DDL))
            session.commit()
        self._table_ready = True

    def _upsert_detected(self, protocol_name: str, column_count: int) -> str:
        """Insert a pending row, or keep the admin's earlier answer.  Returns the status now in force."""
        with self._bridge.SessionFactory() as session:
            row: Sequence[Any] | None = session.execute(
                text("SELECT status FROM scale_conversion_state WHERE protocol_name = :p"), {"p": protocol_name}
            ).fetchone()
            status: str
            if row is None or row[0] == DONE:
                status = PENDING
                session.execute(text("""
                    INSERT INTO scale_conversion_state (protocol_name, status, column_count, detected_at)
                    VALUES (:p, :s, :n, now())
                    ON CONFLICT (protocol_name) DO UPDATE
                       SET status = EXCLUDED.status, column_count = EXCLUDED.column_count, detected_at = now(),
                           decided_at = NULL, started_at = NULL, finished_at = NULL, last_error = NULL
                """), {"p": protocol_name, "s": status, "n": column_count})
            elif row[0] == RUNNING:
                # The process died mid-conversion.  The data change is one atomic transaction, so either nothing or
                # everything was applied; detection above already reflects which.  Offer the tool again.
                status = DEFERRED
                session.execute(text("""
                    UPDATE scale_conversion_state
                       SET status = :s, column_count = :n,
                           last_error = 'The previous conversion was interrupted (MPG stopped while it was running).'
                     WHERE protocol_name = :p
                """), {"p": protocol_name, "s": status, "n": column_count})
            else:
                status = row[0]
                session.execute(text("UPDATE scale_conversion_state SET column_count = :n WHERE protocol_name = :p"),
                                {"p": protocol_name, "n": column_count})
            session.commit()
            return status

    def _set_status(self, protocol_name: str, status: str, *, error: str | None = None, stamp: str | None = None) -> None:
        with self._lock:
            self._status[protocol_name] = status
            if error is not None:
                self._last_error[protocol_name] = error
            elif status != DEFERRED:
                self._last_error.pop(protocol_name, None)
        try:
            self._ensure_table()
            extra: str = f", {stamp} = now()" if stamp in ("decided_at", "started_at", "finished_at") else ""
            with self._bridge.SessionFactory() as session:
                session.execute(
                    text(f"UPDATE scale_conversion_state SET status = :s, last_error = :e{extra} WHERE protocol_name = :p"),  # noqa: S608
                    {"s": status, "e": error, "p": protocol_name},
                )
                session.commit()
        except Exception as exc:
            _log.error("Could not persist scale-conversion status '%s' for '%s': %s", status, protocol_name, exc)

    # ------------------------------------------------------------------ status for the web layer
    def active_protocols(self) -> list[str]:
        with self._lock:
            return sorted(p for p, s in self._status.items() if s in ACTIVE_STATUSES and p in self._items)

    def overall_state(self) -> str:
        """'none' | 'pending' | 'deferred' | 'running'  (pending wins over deferred: an unanswered question comes first)."""
        with self._lock:
            if self._progress.running:
                return RUNNING
            states: set[str] = {self._status.get(p, PENDING) for p in self._items if self._items[p].columns}
            states &= {PENDING, DEFERRED}
        if PENDING in states:
            return PENDING
        if DEFERRED in states:
            return DEFERRED
        return "none"

    def snapshot(self) -> dict[str, Any]:
        """
        Everything the banner, modal and tool page need.  Never touches the database: it runs on every page render, and the
        database may be down (that is exactly when the bridge is reconnecting).  The size estimate is computed off-thread.
        """
        state: str = self.overall_state()
        with self._lock:
            protocols: list[dict[str, Any]] = [
                {
                    "protocol_name": p,
                    "status": self._status.get(p, PENDING),
                    "column_count": len(item.columns),
                    "kind": "narrow" if item.wide_table_name is None else "wide",
                    "factor": format(next(iter(item.columns.values())).factor, "f") if item.columns else "",
                    "example_columns": sorted(item.columns)[:5],
                    "last_error": self._last_error.get(p),
                }
                for p, item in sorted(self._items.items()) if item.columns
            ]
            prog: dict[str, Any] = self._progress.snapshot()
            estimate: dict[str, Any] | None = self._estimate
        return {
            "state": state,
            "protocols": protocols,
            "progress": prog,
            "column_total": sum(p["column_count"] for p in protocols),
            "any_wide": any(p["kind"] == "wide" for p in protocols),
            "any_narrow": any(p["kind"] == "narrow" for p in protocols),
            "show_modal": state == PENDING,                    # unanswered question: persistent modal + banner
            "show_menu": state in (DEFERRED, RUNNING),         # answered "No" (or a run failed): tool stays in the menu
            "last_error": next((p["last_error"] for p in protocols if p["last_error"]), None),
            "estimate": estimate or {"bytes": None, "text": "several minutes — longer on a very large database"},
        }

    def refresh_estimate(self) -> None:
        """Compute the size/time estimate on a daemon thread (database round-trips must never block a page render)."""
        with self._lock:
            if self._estimate_busy:
                return
            self._estimate_busy = True

        def work() -> None:
            try:
                total: int = self._estimate_bytes()
                low: int
                high: int
                low, high = estimate_seconds(total)
                est: dict[str, Any] = {
                    "bytes": total, "low_s": low, "high_s": high,
                    "disk_text": humanize_bytes(int(total * _EST_EXPANSION_FACTOR)),
                    "text": f"{humanize_duration(low)} to {humanize_duration(high)}" if high - low > 120 else humanize_duration(high),
                }
                with self._lock:
                    self._estimate = est
            except Exception as exc:
                _log.debug("scale-conversion size estimate unavailable: %s", exc)
            finally:
                with self._lock:
                    self._estimate_busy = False

        threading.Thread(target=work, name="scale-conversion-estimate", daemon=True).start()

    def progress(self) -> dict[str, Any]:
        with self._lock:
            return self._progress.snapshot()

    # ------------------------------------------------------------------ admin decisions
    def decline(self) -> int:
        """The admin chose "No": keep compat mode and expose the tool in the Timescale menu.  Returns protocols affected."""
        n: int = 0
        for p in self.active_protocols():
            with self._lock:
                if self._status.get(p) != PENDING:
                    continue
            self._set_status(p, DEFERRED, stamp="decided_at")
            n += 1
        if n:
            _log.info("Admin deferred the TimescaleDB scale conversion for %d protocol(s); the tool is available in the Timescale DB menu.", n)
        return n

    def start(self) -> bool:
        """Start the conversion on a background thread.  False if nothing to do or one is already running."""
        with self._lock:
            if self._progress.running:
                return False
            targets: list[str] = [p for p, s in self._status.items() if s in (PENDING, DEFERRED) and p in self._items and self._items[p].columns]
            if not targets:
                return False
            self._progress = ProgressState(running=True, phase="Preparing", started_at=time.time(), protocols_total=len(targets))
            for p in targets:
                self._status[p] = RUNNING
        for p in targets:
            self._set_status(p, RUNNING, stamp="started_at")
        self._thread = threading.Thread(target=self._run, args=(targets,), name="scale-conversion", daemon=True)
        self._thread.start()
        return True

    # ------------------------------------------------------------------ messaging
    def _send(self, message: str, title: str, priority: int = 0) -> None:
        try:
            from classes.messaging.message_handler import send_message
            send_message(message=message, title=title, priority=priority)
        except Exception as exc:  # messaging is best-effort
            _log.warning("Could not send scale-conversion notification: %s", exc)

    def _send_startup_reminder(self, protocol_name: str) -> None:
        """
        One push notification per protocol per process start, while a conversion is still waiting (pending or deferred).
        It is never repeated on a timer, and a reconnect inside the same process does not repeat it.
        """
        with self._lock:
            if protocol_name in self._reminded or self._status.get(protocol_name) not in (PENDING, DEFERRED):
                return
            self._reminded.add(protocol_name)
            answered: bool = self._status.get(protocol_name) == DEFERRED
        where: str = ("Run it from the Timescale DB menu -> Data Conversion when convenient." if answered
                      else "Open the MPG web UI and answer the \u201cRun data conversion now?\u201d prompt.")
        self._send(f"MPG: TimescaleDB data conversion is waiting ({protocol_name}). {where}", "MPG data conversion reminder", 0)


    # ------------------------------------------------------------------ sizing
    def _estimate_bytes(self) -> int:
        tables: list[str] = ["device_metrics_narrow"] + [i.wide_table_name for i in self._items.values() if i.columns and i.wide_table_name]  # narrow-only: narrow table only
        total: int = 0
        with self._bridge.SessionFactory() as session:
            for t in tables:
                try:
                    total += int(session.execute(text("SELECT COALESCE(hypertable_size(CAST(:t AS regclass)), 0)"), {"t": t}).scalar() or 0)
                except Exception:
                    session.rollback()
        return total

    # ------------------------------------------------------------------ the conversion engine
    def _set_phase(self, phase: str, percent: float | None = None, **fields: Any) -> None:
        with self._lock:
            self._progress.phase = phase
            if percent is not None:
                self._progress.percent = max(self._progress.percent, min(100.0, percent))  # never goes backwards
            for k, v in fields.items():
                setattr(self._progress, k, v)

    def _run(self, targets: list[str]) -> None:
        failures: list[str] = []
        done_columns: int = 0
        t0: float = time.time()
        try:
            for idx, protocol_name in enumerate(targets):
                lo: float = 100.0 * idx / len(targets)
                hi: float = 100.0 * (idx + 1) / len(targets)
                self._set_phase(f"Converting {protocol_name}", lo, protocol_name=protocol_name, protocols_done=idx)
                with self._lock:
                    item: ConversionItem = self._items[protocol_name]
                    n_cols: int = len(item.columns)
                try:
                    self._convert_protocol(item, lo, hi)   # marks the protocol DONE the moment the data change commits
                    done_columns += n_cols
                except Exception as exc:
                    _log.exception("Scale conversion failed for protocol '%s'", protocol_name)
                    failures.append(f"{protocol_name}: {exc}")
                    with self._lock:
                        still_pending: bool = protocol_name in self._items
                    if still_pending:
                        # The data transaction rolled back (or never started), so the protocol is exactly as before: stay in compat
                        # mode and offer a retry from the menu.
                        self._set_status(protocol_name, DEFERRED, error=str(exc), stamp="finished_at")
        finally:
            ok: bool = not failures
            with self._lock:
                self._progress.running = False
                self._progress.finished = True
                self._progress.ok = ok
                self._progress.error = "; ".join(failures) if failures else None
                self._progress.finished_at = time.time()
                if ok:
                    self._progress.percent = 100.0
                    self._progress.phase = "Done"
                else:
                    self._progress.phase = "Stopped with errors"
            mins: int = max(1, int(round((time.time() - t0) / 60)))
            if ok:
                with self._lock:
                    warn: str | None = self._progress.last_warning
                extra: str = f" Note: {warn[:200]}" if warn else ""
                self._send(f"MPG: TimescaleDB data conversion finished successfully ({done_columns} column(s), about {mins} min). "
                           f"Historical values now use the new unit scale.{extra}", "MPG data conversion", 0)
            else:
                self._send(f"MPG: TimescaleDB data conversion FAILED — {'; '.join(failures)[:300]}. Your data is unchanged and still "
                           "being written consistently. Retry from the Timescale DB menu → Data Conversion.", "MPG data conversion", 1)

    def _chunks(self, session: Session, table: str) -> list[str]:
        return list(session.execute(text("SELECT CAST(c AS text) FROM show_chunks(CAST(:t AS regclass)) AS c"), {"t": table}).scalars().all())

    def _decompress(self, table: str, lo: float, hi: float, label: str) -> None:
        """Decompress chunk by chunk (each in its own short transaction) so the thermometer moves and locks stay short."""
        hm: HyperTableManager | None = self._bridge.hypertable_mgr
        with self._bridge.SessionFactory() as session:
            chunks: list[str] = self._chunks(session, table)
        total: int = max(len(chunks), 1)
        self._set_phase(label, lo, chunks_done=0, chunks_total=len(chunks))
        for i, chunk in enumerate(chunks, 1):
            try:
                with self._bridge.SessionFactory() as session:
                    with session.begin():
                        if hm is not None:
                            hm.set_lock_timeout(session, hm.get_dynamic_settings_helper()["lock_timeout"])
                        session.execute(text("CALL convert_to_rowstore(CAST(:c AS regclass), if_columnstore => true)"), {"c": chunk})
            except Exception as exc:
                # Best effort — a chunk that cannot be decompressed will make the ALTER fail loudly (and roll back) below.
                _log.warning("Could not decompress %s: %s", chunk, exc)
                self._set_phase(label, None, last_warning=f"Could not decompress {chunk}: {exc}")
            self._set_phase(f"{label} ({i} of {len(chunks)})", lo + (hi - lo) * i / total, chunks_done=i, chunks_total=len(chunks))

    def _convert_protocol(self, item: ConversionItem, lo: float, hi: float) -> None:
        if item.wide_table_name is None:
            self._convert_narrow_only(item, lo, hi)
            return
        bridge: timescaledb = self._bridge
        rollup_mgr: RollupManager | None = bridge.rollup_mgr
        hypertable_mgr: HyperTableManager | None = bridge.hypertable_mgr
        if rollup_mgr is None or hypertable_mgr is None:
            raise RuntimeError("The bridge is not connected to TimescaleDB yet. Try again in a minute.")

        span: float = hi - lo
        wide: str = item.wide_table_name
        narrow: str = "device_metrics_narrow"
        cols: list[ConversionColumn] = list(item.columns.values())
        suffix: str = wide.removeprefix("device_metrics_")
        view_names: list[str] = [f"{g}_rollup_{suffix}" for g in ("hourly", "daily", "weekly", "monthly")]
        narrow_views: list[str] = ["hourly_rollup_narrow", "daily_rollup_narrow", "weekly_rollup_narrow", "monthly_rollup_narrow"]
        paused: dict[str, list[int]] = {}

        # Stage weights (percent of this protocol's share)
        w_prep: float = 0.04
        w_dec_wide: float = 0.28
        w_dec_narrow: float = 0.28
        w_alter: float = 0.20
        w_rollups: float = 0.20
        a: float = lo
        def seg(w: float) -> tuple[float, float]:
            nonlocal a
            start: float = a
            a += span * w
            return start, a

        bridge.migration_in_progress.set()          # pause the flush worker (nesting-safe)
        try:
            # 1. validate against the live catalog: refuse to run if the scale has already been changed by someone else.
            s: float
            e: float
            s, e = seg(w_prep)
            self._set_phase("Checking the catalog", s)
            with bridge.SessionFactory() as session:
                pid: int = session.execute(text("SELECT protocol_id FROM protocol_registry WHERE protocol_name = :p"),
                                           {"p": item.protocol_name}).scalar_one()
                rows: Sequence[Sequence[Any]] = session.execute(text("SELECT clean_column_name, unit_mod, data_type FROM metric_catalog WHERE protocol_id = :pid"),
                                       {"pid": pid}).fetchall()
            catalog: dict[str, tuple[float | None, str]] = {r[0]: (r[1], str(r[2]).upper()) for r in rows}
            for c in cols:
                cur: tuple[float | None, str] | None = catalog.get(c.column)
                if cur is None or cur[0] is None or abs(float(cur[0]) - c.old_unit) > _NUMERIC_EPSILON:
                    message: str = (f"Column '{c.column}' no longer matches the scale recorded when it was detected; "
                                    "restart MPG so detection runs again.")
                    raise RuntimeError(message)
            # Every table involved: pause its compression job for the duration.
            for t in (wide, narrow):
                with bridge.SessionFactory() as session:
                    paused[t] = hypertable_mgr.pause_compression_job_for_table(session, t)
                    session.commit()

            # 2. tear down this protocol's wide rollups (they SELECT the columns by name and block ALTER TYPE).
            self._set_phase("Removing the wide-table rollups", e - (e - s) * 0.5)
            with bridge.SessionFactory() as session:
                rollup_mgr.drop_protocol_rollup(session=session, view_names=view_names)
            rollup_mgr.mark_rollup_setup_complete_helper(item.protocol_name, complete=False)

            # 3. decompress (progress per chunk)
            s, e = seg(w_dec_wide)
            self._decompress(wide, s, e, "Decompressing the wide table")
            s, e = seg(w_dec_narrow)
            self._decompress(narrow, s, e, "Decompressing the shared table")

            # 4. the data change: one atomic transaction -> either all of it applies or none of it.
            s, e = seg(w_alter)
            self._set_phase("Converting stored values and column types", s)
            with bridge.schema_lock:
                with bridge.SessionFactory() as session:
                    with session.begin():
                        bridge.schema_advisory_lock(session)
                        self._alter_wide(session, wide, cols, hypertable_mgr)
                        self._update_narrow(session, narrow, pid, cols)
                        for c in cols:
                            session.execute(text("""
                                UPDATE metric_catalog SET data_type = 'DOUBLE PRECISION', unit_mod = :u
                                 WHERE protocol_id = :pid AND clean_column_name = :c AND unit_mod = :old
                            """), {"u": c.new_unit, "pid": pid, "c": c.column, "old": c.old_unit})
                bridge.sync_single_table_schema(wide)
            # The data change has committed.  From this instant the protocol IS converted: switch the write path to the new scale
            # BEFORE the flush gate is released (finally block below), otherwise a queued reading could be multiplied by the legacy
            # factor and written into the new DOUBLE column.
            mapping: dict[str, tuple[str, str]] = bridge.protocol_metric_mappings.get(item.protocol_name, {})
            for c in cols:
                if c.metric_name in mapping:
                    mapping[c.metric_name] = (c.column, "DOUBLE PRECISION")
            self._mark_converted(item)
            self._set_phase("Converted", e)

            # 5. rebuild the rollups over the converted data and refresh the shared narrow rollups for the rewritten range.
            #    A failure here does NOT undo (or fail) the conversion: the data is correct, rollup_setup_complete stays False so the
            #    bridge rebuilds the rollups on its next reconnect/restart, and the admin can run "Rebuild Rollup Views" at any time.
            s, e = seg(w_rollups)
            try:
                self._set_phase("Rebuilding the rollup views", s)
                rollup_mgr.add_wide_rollup(item.protocol_name, wide, force=True)
                self._set_phase("Refreshing the shared rollups", s + (e - s) * 0.6)
                now: datetime = datetime.now(timezone.utc)
                for v in narrow_views:
                    try:
                        rollup_mgr.refresh_view_range(v, datetime(2000, 1, 1, tzinfo=timezone.utc), now)
                    except Exception as exc:  # non-fatal: the background refresh policy will catch up
                        _log.warning("Could not refresh %s after conversion: %s", v, exc)
                        self._set_phase("Refreshing the shared rollups", None, last_warning=f"Could not refresh {v}: {exc}")
            except Exception as exc:
                _log.exception("Rollups could not be rebuilt after the data conversion of '%s'", item.protocol_name)
                self._set_phase("Rollups need attention", None,
                                last_warning=f"Data converted, but the rollup views could not be rebuilt ({exc}). They are rebuilt "
                                             "automatically at the next reconnect/restart, or use Timescale DB → Rebuild Rollup Views.")
            self._set_phase("Finishing", e)
        finally:
            bridge.migration_in_progress.clear()
            for t, ids in paused.items():
                if not ids:
                    continue
                try:
                    with bridge.SessionFactory() as session:
                        hypertable_mgr.resume_compression_job_for_table(session, ids)
                        session.commit()
                except Exception as exc:
                    _log.warning("Could not resume compression job(s) %s for '%s': %s", ids, t, exc)

    def _convert_narrow_only(self, item: ConversionItem, lo: float, hi: float) -> None:
        """
        Conversion for a protocol that only writes to the shared narrow table: rescale its narrow rows and advance the registry's
        unit_mod in ONE transaction.  No column type changes and no wide rollups are involved; only the shared narrow rollups
        (which aggregate the rewritten values) are refreshed afterwards.
        """
        bridge: timescaledb = self._bridge
        rollup_mgr: RollupManager | None = bridge.rollup_mgr
        hypertable_mgr: HyperTableManager | None = bridge.hypertable_mgr
        if rollup_mgr is None or hypertable_mgr is None:
            raise RuntimeError("The bridge is not connected to TimescaleDB yet. Try again in a minute.")

        narrow: str = "device_metrics_narrow"
        narrow_views: list[str] = ["hourly_rollup_narrow", "daily_rollup_narrow", "weekly_rollup_narrow", "monthly_rollup_narrow"]
        cols: list[ConversionColumn] = list(item.columns.values())
        span: float = hi - lo
        paused: list[int] = []

        bridge.migration_in_progress.set()          # queue new readings while the rows are rewritten
        try:
            self._set_phase("Checking the scale records", lo)
            with bridge.SessionFactory() as session:
                pid: int = session.execute(text("SELECT protocol_id FROM protocol_registry WHERE protocol_name = :p"),
                                           {"p": item.protocol_name}).scalar_one()
                recorded: dict[str, float] = {
                    r[0]: float(r[1]) for r in session.execute(
                        text("SELECT metric_name, unit_mod FROM narrow_scale_registry WHERE protocol_name = :p"), {"p": item.protocol_name})
                }
            for c in cols:
                cur: float | None = recorded.get(c.column)
                if cur is None or abs(cur - c.old_unit) > _NUMERIC_EPSILON:
                    message: str = (f"Metric '{c.column}' no longer matches the scale recorded when it was detected; "
                                    "restart MPG so detection runs again.")
                    raise RuntimeError(message)
            with bridge.SessionFactory() as session:
                paused = hypertable_mgr.pause_compression_job_for_table(session, narrow)
                session.commit()

            self._decompress(narrow, lo + span * 0.05, lo + span * 0.50, "Decompressing the shared table")

            self._set_phase("Converting stored values", lo + span * 0.50)
            with bridge.schema_lock:
                with bridge.SessionFactory() as session:
                    with session.begin():
                        bridge.schema_advisory_lock(session)
                        self._update_narrow(session, narrow, pid, cols)
                        session.execute(
                            text("UPDATE narrow_scale_registry SET unit_mod = :u, recorded_at = now() "
                                 "WHERE protocol_name = :p AND metric_name = :m AND unit_mod = :old"),
                            [{"u": c.new_unit, "p": item.protocol_name, "m": c.column, "old": c.old_unit} for c in cols])
            # committed: the protocol IS converted — switch the write path before the flush gate is released (finally below)
            self._mark_converted(item)
            self._set_phase("Converted", lo + span * 0.80)

            try:
                self._set_phase("Refreshing the shared rollups", lo + span * 0.82)
                now: datetime = datetime.now(timezone.utc)
                for v in narrow_views:
                    try:
                        rollup_mgr.refresh_view_range(v, datetime(2000, 1, 1, tzinfo=timezone.utc), now)
                    except Exception as exc:  # non-fatal: the background refresh policy catches up
                        _log.warning("Could not refresh %s after conversion: %s", v, exc)
                        self._set_phase("Refreshing the shared rollups", None, last_warning=f"Could not refresh {v}: {exc}")
            except Exception as exc:
                self._set_phase("Rollups need attention", None, last_warning=f"Data converted, but the shared rollups could not be refreshed ({exc}). "
                                                                           "Use Timescale DB → Rebuild Rollup Views.")
            self._set_phase("Finishing", hi)
        finally:
            bridge.migration_in_progress.clear()
            if paused:
                try:
                    with bridge.SessionFactory() as session:
                        hypertable_mgr.resume_compression_job_for_table(session, paused)
                        session.commit()
                except Exception as exc:
                    _log.warning("Could not resume compression job(s) %s for '%s': %s", paused, narrow, exc)

    def _mark_converted(self, item: ConversionItem) -> None:
        """Compat mode off for this protocol, state DONE.  Called as soon as the data transaction commits."""
        with self._lock:
            self._items.pop(item.protocol_name, None)
        self.publish_factors(item.protocol_name)
        self._set_status(item.protocol_name, DONE, stamp="finished_at")

    # --- SQL ------------------------------------------------------------------------------------------------------
    @staticmethod
    def _ident(name: str) -> str:
        """Column/table names come from metric_catalog/protocol_registry, not user input, but quote defensively anyway."""
        return '"' + name.replace('"', '""') + '"'

    def _alter_wide(self, session: Session, wide: str, cols: list[ConversionColumn], hypertable_mgr: Any) -> None:
        # numeric division keeps 12345 -> 1234.5 exact before the cast to double (no float-divide artifacts)
        clauses: list[str] = []
        for c in cols:
            q: str = self._ident(c.column)
            clauses.append(f"ALTER COLUMN {q} TYPE double precision USING ({q}::numeric / {c.factor.normalize():f})::double precision")
        stmt: str = f"ALTER TABLE {self._ident(wide)} " + ", ".join(clauses)  # noqa: S608
        try:
            with session.begin_nested():
                session.execute(text(stmt))
        except Exception as first:
            # Some TimescaleDB versions refuse a type change while compression is enabled on the hypertable.  Disable it,
            # retry, and let add_wide_rollup() (step 5) restore the compression settings and policy.
            if "compress" not in str(first).lower():
                raise
            _log.warning("ALTER TYPE refused while compression is enabled on %s (%s); disabling compression and retrying.", wide, first)
            with session.begin_nested():
                session.execute(text("SELECT remove_compression_policy(CAST(:t AS regclass), if_exists => true)"), {"t": wide})
                session.execute(text(f"ALTER TABLE {self._ident(wide)} SET (timescaledb.compress = false)"))  # noqa: S608
                session.execute(text(stmt))

    def _update_narrow(self, session: Session, narrow: str, protocol_id: int, cols: list[ConversionColumn]) -> None:
        """
        The shared narrow table already stores floats, so no retype — only the old-scale history needs rescaling.
        Scoped by device (device_info.protocol_id) AND metric name, because other protocols can reuse the same metric names.
        Rows written while in compat mode were ALSO stored at the old scale (see the write path), so the whole history is uniform.
        """
        by_factor: dict[Decimal, list[str]] = {}
        for c in cols:
            by_factor.setdefault(c.factor, []).append(c.column)
        for factor, names in by_factor.items():
            session.execute(text(f"""
                UPDATE {self._ident(narrow)} n
                   SET metric_value = (n.metric_value::numeric / :f)::double precision
                  FROM device_info d
                 WHERE d.device_info_id = n.device_info_id
                   AND d.protocol_id = :pid
                   AND n.metric_name = ANY(:names)
                   AND n.metric_ascii IS NULL
            """), {"f": format(factor.normalize(), "f"), "pid": protocol_id, "names": names})  # noqa: S608
