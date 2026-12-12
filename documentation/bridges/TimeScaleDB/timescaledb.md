# TimescaleDB Module for Multi Protocol Gateway

---

## Overview

The TimescaleDB module is a **bridge transport** for the Multi Protocol Gateway (MPG). It does not scrape anything itself. A scraper transport (for example a Modbus TCP connected inverter) reads the device, the gateway filters and forwards each completed reading to every bridge the scraper is linked to, and this module persists it in a **TimescaleDB (PostgreSQL)** database.

The module:

- Writes every reading to two hypertables, a **narrow** table (one row per metric) and, for protocols with fewer than 160 metrics, a **wide** table (one row per device per reading)
- Maintains the metadata tables that describe the devices, protocols and metrics it has seen
- Skips readings that have stopped changing (**stale data**) and asks the gateway to reconnect the scraper
- Buffers readings to a disk **backlog** while the database is unreachable and replays them after it comes back
- Manages compression, retention and hourly / daily / weekly / monthly **rollup views** (continuous aggregates)
- Provides web UI tools for correcting, exporting, shifting and re-importing historical data, and read-only diagnostic panels

---

## Architecture Overview

```text
[ Inverter / Device ]
          |   Modbus / CAN / serial - the scraper transport reads register groups
          v
[ Scraper transport ]
          |
          v
[ Protocol Gateway ]   applies the variable mask / screen, then forwards a completed
          |            reading to each linked bridge (bridge = transport.<timescaledb section>)
          v
[ TimescaleDB bridge:  write_data() ]   resolves the device, stamps m_time, queues the reading
          |
          v
[ In-memory flush queue ] --> [ Flush worker thread ]   stale check, type coercion, validation
          |                              |
          |                              +--> [ SQLite backlog ] when the database is down
          |                                        replayed after the bridge reconnects
          v   one transaction per reading
[ device_metrics_narrow + device_metrics_wide__<protocol> hypertables ]
          |
          v
[ Continuous aggregates: hourly / daily / weekly / monthly rollup views ]
          |
          v
[ Grafana / SQL ]
```

---

## What the TimescaleDB Module Does

### How Data Flows Through MPG

#### 1. Startup

1. The gateway reads `config.cfg` and builds every `[transport.*]` section. A scraper names its bridge with `bridge = transport.<section>`.
2. The TimescaleDB bridge reads its settings, fixes the timestamp mode (see section 6.5), and sizes its connection pool automatically (see *Connection pool* below).
3. It first checks that the database's add-ons are up to date (see *Upgrading the database* below), waiting up to about 30 seconds if the database is still starting. It then connects, creating the target database if it does not exist, and makes sure the `timescaledb` and `timescaledb_toolkit` extensions exist in it, running `CREATE EXTENSION IF NOT EXISTS` for any that are missing, and checks the installed TimescaleDB version (see the note below). It clears out any idle connections that a crashed earlier client left holding locks, creates the shared tables, and starts the flush worker thread. If the database cannot be reached at all, MPG does **not** stop: it carries on without it and finishes this step later (see *Starting when the database is not ready* below).
4. For each scraper, the gateway calls the bridge's `init_bridge()`. The first time the bridge sees a protocol it registers the protocol in `protocol_registry`, records the protocol's metrics in `metric_catalog`, creates that protocol's wide table and its columns (if it has fewer than 160 metrics), and then sets up the hypertables, compression and retention policies, and the rollup views. It also records the scraper's `read_interval`, which the dynamic chunk sizing uses (see *Hypertables, Compression and Retention*).

> **Extensions:** the bridge checks `pg_extension` at startup and runs `CREATE EXTENSION IF NOT EXISTS timescaledb;` and `CREATE EXTENSION IF NOT EXISTS timescaledb_toolkit;` for any that are missing, so a TimescaleDB image needs no extra setup. An extension that is already installed is left alone. Creating one requires a database user allowed to create extensions (typically a superuser) and a server with TimescaleDB installed; a plain PostgreSQL server does not have it. If creation fails, the log gives the reason and the bridge does not start. In that case, create the extension once as a superuser in the target database.
>
> **Version requirement:** the module uses TimescaleDB's current columnstore API and has no fallbacks for older servers, so it requires **TimescaleDB 2.18.0 or newer**. The bridge records the installed version at startup. If it is older, the log says so (*TimescaleDB x.y.z is too old*) and the bridge does not start; upgrade the server image and run `ALTER EXTENSION timescaledb UPDATE;` (see *Upgrading TimescaleDB* in section 6.1). If the server provides a newer TimescaleDB than the one installed in your database, which is normal after a Docker image upgrade, the log shows a warning, and MPG can update the extension for you if you turn on `auto_update_extensions` (see *Upgrading TimescaleDB* in section 6.1).

#### 2. Scrape and filter

Each scraper reads its register groups on its own `read_interval`. The gateway's `read_mode` (`[general]`) only changes how scrapers are scheduled against each other; every mode hands finished data to bridges the same way. The gateway keeps only the metrics enabled by the protocol's variable mask / screen, which is why the mask decides which metrics end up in the database.

#### 3. Hand-off to the bridge

With `write_requires_complete_cycle = true` (the default) the gateway forwards a reading only after the scraper has completed its whole cycle without error, so a partly read cycle is never written as a partly filled row.

For each forwarded reading, `write_data()`:

1. Finds or creates the device's row in `device_info` (unique per scraper transport section name) and caches its ID, also remembering it in the backlog file so it is still known after a restart (see *Starting when the database is not ready*)
2. Stamps one `m_time` on the whole reading, using the **bridge's clock at the moment of receipt** (local timezone, or UTC if `use_utc_timestamp = true`), not a timestamp from the device
3. Puts the reading on an in-memory queue and returns immediately, so a slow database never stalls scraping

#### 4. The flush worker

A single background thread takes readings off the queue, one at a time:

1. **Waits** while a rebuild, Delete Columns or Metrics Edit is running. Readings queue up in memory and are written afterwards.
2. **Checks for stale data** (see *Stale Data Handling*). A stale reading is skipped entirely.
3. **Coerces types.** Each metric name is mapped to its SQL-safe column name and declared type. Wide-table values are converted to that type; narrow values are kept as raw key/value pairs.
4. **Validates the wide row** against the wide table's known columns (see *Wide Table Column Deletion* in section 4.2 for the two mismatch cases).
5. **Writes in a single transaction:** first the narrow rows, then the wide row. Both commit together or neither does.

#### 5. What one reading produces

| Table | Rows written | Details |
| --- | --- | --- |
| `device_metrics_narrow` | One per metric | Numbers and booleans go to `metric_value` (booleans as 1/0). A text metric goes to `metric_ascii` with `metric_value` = 0. For an enum metric, `metric_value` keeps the numeric code and its description goes to the same row's `metric_ascii`. Duplicates of the same `(m_time, device_info_id, metric_name)` are ignored. |
| `device_metrics_wide__<protocol>` | One per device | One column per metric, in the declared type, plus a `<metric>_desc` TEXT column for enum metrics. A plain insert. Columns with no value in the reading are stored as NULL. Protocols with 160 or more metrics have no wide table and are narrow-only. |

#### 6. When the write fails

- **Database error during the write:** the transaction is rolled back. If `enable_persistent_storage` is on and the bridge already considers itself disconnected, the reading is saved to the disk backlog. A database error also marks the bridge disconnected and starts the reconnect thread.
- **A scraped metric has no wide-table column:** the whole reading is dropped for that cycle, narrow and wide. The log shows *Database schema is still missing columns after resync* (see section 4.2).

### Stale Data Handling

The module treats a scraper's data as **stale** when *every* value in a reading is unchanged (numbers within a small tolerance, everything else exactly equal) from the last reading that did change, and that has been true for longer than `stale_data_timeout` **seconds**.

When data is stale:

1. **The reading is not written.** Neither the narrow nor the wide table gets a row, so a frozen scraper leaves a gap in the data rather than a run of identical rows. Writing resumes with the first reading in which any value changes.
2. **The bridge asks the gateway to reconnect the scraper.** The gateway marks the scraper disconnected and clears its last-read time, so it reconnects on its next cycle. The first request is made as soon as the stale timeout has elapsed. Further requests follow while the data stays stale, up to `max_stale_attempts` requests in total, with at least `retry_delay_mins` **minutes** between them. Because staleness is evaluated as each reading reaches the flush worker, the spacing is rounded up to a whole scrape interval.
3. **An alert is sent** with each request through the notification channels in `[messages]` (Pushover, Telegram).
4. **Everything resets** as soon as a reading with a changed value arrives: the attempt counter, the retry timer and the stale flag.

| Setting | Default | Unit | Description |
| --- | --- | --- | --- |
| `stale_data_timeout` | `300` | seconds | How long every value must stay unchanged before the data is stale. `300` is 5 minutes. |
| `max_stale_attempts` | `3` | requests | Maximum reconnect requests per stale period. `0` disables reconnect requests and stale alerts; stale readings are still skipped. |
| `retry_delay_mins` | `5` | minutes | Minimum wait between reconnect requests while the data remains stale. |

> **Note:** a device that genuinely reports identical values for every metric (for example, an idle or switched-off device) is indistinguishable from a frozen one. Its readings will be skipped after the timeout and reconnect requests will be made. Raise `stale_data_timeout`, or set `max_stale_attempts = 0`, if that applies to you.

### Database Connection, Backlog and Reconnect

The bridge keeps working through database outages.

**Backlog.** While the database is unreachable, readings are appended to a SQLite file (`<backlog_storage_path>/<backlog_file_name>.db`, with the path relative to the MPG application directory; in Docker, `/app/backlogs`). After the connection is restored, the backlog is replayed through the normal flush path.

- `max_backlog_size` caps the number of stored points. When it is exceeded, the **oldest** points are evicted first.
- `max_backlog_age` is applied when the backlog is **loaded from disk at startup**: older points are discarded then. While running, only the size cap is enforced.
- Readings still in the in-memory queue when MPG shuts down are not written to the backlog.

**Reconnect.** When a write fails with a database error, a background thread retries the connection:

1. It waits `reconnect_delay` **seconds**, then tries to connect.
2. With `use_exponential_backoff = true`, the delay doubles after each failure, up to `max_reconnect_delay` **seconds**. Otherwise the delay stays fixed.
3. `reconnect_attempts` limits the tries; `0` means no limit. If all attempts fail, the next failed write starts another reconnect cycle.
4. On success, the bridge rebuilds its in-memory view of the registered protocols and rollup views, then replays the backlog. If MPG started while the database was down, it first finishes the start-up work it had to skip (add-ons, tables, device numbers).

| Setting | Default | Unit | Description |
| --- | --- | --- | --- |
| `enable_persistent_storage` | `true` | | Enable the disk backlog. |
| `backlog_storage_path` | `backlogs` | | Folder for the backlog file. |
| `backlog_file_name` | `timescaledb_backlog` | | Backlog file name (`.db` is added). The web UI pre-fills `no_connect_timescale_backlog`. |
| `max_backlog_size` | `10000` | points | Maximum stored points. |
| `max_backlog_age` | `86400` | seconds | Maximum age of a stored point, applied at load (24 hours). |
| `reconnect_attempts` | `5` | tries | Maximum tries per reconnect cycle; `0` = unlimited. |
| `reconnect_delay` | `5` | seconds | Initial wait between tries. |
| `use_exponential_backoff` | `true` | | Double the wait after each failed try. |
| `max_reconnect_delay` | `300` | seconds | Upper limit on the wait (5 minutes). |

**Connection pool.** The pool size is calculated automatically as the larger of 2 and *(number of scrapers + 3)*, which leaves room for the flush worker, the rollup refresh thread, schema work and the reconnect thread. It is not a user setting. `pool_size`, `max_overflow` and `pool_recycle` do not appear in the configuration and are ignored if present.

### Starting when the database is not ready

This section explains what MPG does if the database is not available when MPG starts. A typical cause for this scenario is when you update the MPG and TimescaleDB Docker containers at the same time: MPG is ready in seconds, while the database may need longer, or may be restarting.

#### **What you can expect**

1. **MPG waits briefly.** It tries the database about every 2 seconds for up to about 30 seconds, which is normally enough for a database that is just starting.
2. **MPG starts anyway if the database is still not there.**  Your inverters and other devices are read as usual.
3. **Readings are saved to a file instead.** Every reading is stored in the backlog file on disk (the same file used for any other outage; see *Backlog* above), so nothing is lost while the Timescale database is down.
4. **MPG keeps trying in the background.** It uses the reconnect settings above (`reconnect_delay`, `use_exponential_backoff` and so on).
5. **When the database answers, MPG finishes getting ready.** It sets up the tables and add-ons it had to skip, then sends all the saved readings to the database, oldest first.

You will see lines such as *Initial connect failed* and *database unreachable* in the log. They are warnings that MPG is saving readings for later, not signs of a crash.

**How MPG knows which device a saved reading belongs to.** The database gives every device a number, and each reading must carry that number when it is stored. While the database is down, MPG cannot ask for it, so it:

- **remembers the numbers.** Each time the database hands out a device number, MPG writes it down in the backlog file. After a restart it reads the numbers back, so readings are labelled correctly even if the database is still unavailable.
- **marks readings from a brand-new device.** If a device has never reached the database, its readings are saved with the device's name (the transport_name in your configuration file ie. [transport.Inverter_read] ) and no number. MPG fills in the number, and creates the device if needed, as soon as the database is back. Nothing is thrown away because of this.
- **double-checks the numbers.** Before a remembered number is used for storing, MPG confirms it with the database. If the database was deleted and recreated in the meantime, the correct number is used.

> **Keep the backlog file.** The remembered numbers and the saved readings live in the backlog file (`backlog_storage_path` and `backlog_file_name`; in Docker, `/app/backlogs`). Keep that folder on a Docker volume or a bind mount so it survives container upgrades. If it is lost, MPG still works, but the first start with an unavailable database cannot label readings of the devices it no longer remembers until the database is back. This also needs `enable_persistent_storage = true`, which is the default.

#### **Limits to be aware of**

- Readings are only saved while MPG is running. Time during which MPG was not running, for example while its own container was stopped, leaves a gap that cannot be filled in afterwards.
- The backlog holds at most `max_backlog_size` readings (default 10,000), and readings older than `max_backlog_age` are discarded when MPG starts. A long outage can therefore lose the oldest readings.  At a read every 15 seconds, 10,000 readings gives you about 40 hours of storage.
- InfluxDB bridges already work this way and are not affected.

### Upgrading the database: how MPG handles it

**Two parts, upgraded separately.** TimescaleDB is made of two parts. The *server* is the program that runs in the Docker image. The *add-ons* (called extensions: `timescaledb` and `timescaledb_toolkit`) are installed inside each individual database. Pulling a new image upgrades the server, but each database still remembers the add-on version it was created with, until the add-ons are updated too.

**What used to go wrong.** A new image often contains only the newest add-on files. A database that still asks for the old version then fails with an error like *could not access file "timescaledb-2.25.1": No such file or directory*, and MPG could not connect. The fix was to run `ALTER EXTENSION timescaledb UPDATE;` by hand.

**What MPG does now.** With `auto_update_extensions = true` (the default), MPG repairs this itself, before anything else connects:

1. It runs the update first, as the very first thing in a fresh connection, because that is the only moment the update works.
2. It does this for three databases: your own database, the `postgres` database (the server's built-in maintenance database), and `template1` (the pattern from which new databases are copied, so that new databases do not start out with old add-ons).
3. If the add-ons are already current, nothing changes.
4. It repeats the check whenever it has to reconnect, so a database that is upgraded while MPG keeps running is repaired as well, without restarting MPG.
5. If the database is not ready yet (for example it is still restarting after the upgrade), MPG waits briefly as described in *Starting when the database is not ready*.

**What you need to do.** Normally nothing. Upgrade the TimescaleDB image and start the containers in any order, or at the same time.

#### **When MPG cannot fix it by itself**

| Situation | What it means | What to do |
| --- | --- | --- |
| The database user is not allowed to update add-ons | The update needs a user that owns the add-ons, normally a superuser (the default user in the Docker setup is one). | The log shows the reason and the exact command. Run it once as a superuser. |
| `auto_update_extensions = false` | MPG never changes the add-ons. | Run `ALTER EXTENSION timescaledb UPDATE;` and `ALTER EXTENSION timescaledb_toolkit UPDATE;` by hand, as the first command of a new `psql` session. |
| The new image is too far ahead of the database | Some releases cannot be skipped. | Start the intermediate image version, let the update finish, then move to the newest. |
| The image is older than the database (a downgrade) | Add-ons cannot be downgraded. | Go back to the newer image, or restore a backup taken before the upgrade. |

Back up the database before upgrading: updating add-ons cannot be undone.

### Hypertables, Compression and Retention

Both raw tables are hypertables partitioned on `m_time` (created with TimescaleDB's current `by_range` interface). Compression segments the narrow table by `device_info_id, metric_name` and the wide table by `device_info_id`, both ordered by `m_time DESC`.

**Compression is TimescaleDB's columnstore.** TimescaleDB now calls compressed storage the *columnstore*. This guide and the admin screens keep the word *compression*, but the module uses the columnstore API throughout: it enables compression on a table with `timescaledb.enable_columnstore`, `timescaledb.compress_segmentby` and `timescaledb.compress_orderby`, schedules it with `add_columnstore_policy`, and converts individual chunks with `convert_to_columnstore` and `convert_to_rowstore`. The background job a columnstore policy creates is still named `policy_compression` by TimescaleDB, which is what the Background Job Status panel shows. Rollup views use the same settings.

**Settings are checked before they are applied.** Before changing a table, the bridge confirms that every segment-by and order-by column exists on the table, that the order-by terms are valid (`column [ASC|DESC] [NULLS FIRST|LAST]`), that no column is in both lists, and that no JSON or array column is used. Intervals (chunk, compress-after, retention, rollup) must also be plain intervals such as `1 day` or `2 weeks`. If anything is invalid, the log shows *Not enabling columnstore on `<table>`: `<reason>`* (or *Invalid ... interval*), the table and its existing policies are left exactly as they were, and the bridge carries on.

**Chunk size and compression timing.** With `enable_dynamic_chunk_sizing = true` (the default), each raw table's chunk interval and compress-after interval are chosen from its live write load. The load is the number of metrics each device contributes multiplied by its writes per day, summed over the devices feeding that table (all of them for the narrow table, just that protocol's devices for a wide table):

| Load (metric-writes/day) | Band | Chunk interval | Compress after |
| --- | --- | --- | --- |
| up to 288,000 | Group 1 (light) | 7 days | 14 days |
| up to 576,000 | Group 2 | 3 days | 7 days |
| up to 1,152,000 | Group 3 | 1 day | 3 days |
| up to 2,016,000 | Group 4 | 12 hours | 36 hours |
| above 2,016,000 | Group 5 (heavy) | 6 hours | 18 hours |

If dynamic sizing is off, or a table has no live data yet, the static defaults apply: **1 day** chunks compressed after **3 days** for the narrow table, and **7 day** chunks compressed after **14 days** for wide tables. The band boundaries and static defaults are set in the code, not in `config.cfg`. The [Compression & Retention Status panel](#49-bridge-diagnostic-panels) shows the band each table currently falls in.

**Retention.** `drop_after` (default `1 year`) is the retention period for the raw tables **and** for every rollup view. Data older than that is dropped automatically, so rollups do not outlive the raw data.

| Setting | Default | Description |
| --- | --- | --- |
| `enable_compression` | `true` | Compress older chunks. |
| `enable_dynamic_chunk_sizing` | `true` | Pick chunk and compression intervals from the live write load (table above). |
| `drop_after` | `1 year` | Retention period for raw data and rollup views. |
| `migrate_data` | `true` | Migrate existing data when hypertables and rollups are created or rebuilt. Set to `false` to start fresh with the new schema. |
| `auto_update_extensions` | `true` | At startup, update the TimescaleDB and Toolkit extensions when the server provides newer versions than the database has installed. See *Upgrading TimescaleDB* in section 6.1. |

### Rollup Views

With `enable_rollups = true` (the default) the bridge creates continuous aggregates for the narrow table and for each wide table:

- `hourly_rollup_narrow`, `daily_rollup_narrow`, `weekly_rollup_narrow`, `monthly_rollup_narrow`
- `hourly_rollup_wide__<protocol>`, `daily_rollup_wide__<protocol>`, `weekly_rollup_wide__<protocol>`, `monthly_rollup_wide__<protocol>`

Each view holds, for every metric and device per time bucket, the **minimum**, the **maximum** and a statistical summary (`stats_agg` from `timescaledb_toolkit`) from which averages and similar statistics can be derived. Narrow views also group by `metric_name`. Wide views leave out TEXT and BOOLEAN columns.

The views are layered: hourly is built from the raw table, daily from hourly, and weekly from daily. **Monthly is built directly from the raw table**, because a month is not a whole multiple of a week and TimescaleDB cannot stack it on the weekly view.

Buckets are aligned with `time_bucket(interval, m_time, '<machine timezone>')`, where the timezone is `UTC` when `use_utc_timestamp = true` and the machine's local timezone otherwise. Day, week and month boundaries therefore fall at local midnight in local mode (see section 6.5).

**Keeping views current.** Each view has a TimescaleDB refresh policy. Separately, with `enable_auto_refresh = true` the bridge refreshes all views itself every `auto_refresh_interval` seconds (default `21600`, 6 hours), The **Rebuild Rollup Views** tool (section 4.6) does a manual refresh or rebuild, and section 4.7 explains when to refresh the rollups after a Timeshift import.

| Setting | Default | Description |
| --- | --- | --- |
| `enable_rollups` | `true` | Create the rollup views. |
| `enable_auto_refresh` | `true` | Refresh the views periodically from the bridge. |
| `auto_refresh_interval` | `21600` | Seconds between refreshes (6 hours). |
| `full_refresh_on_startup` | `false` | `false`: at startup, fully refresh only the rollups whose views were just created or rebuilt. `true`: always fully refresh every rollup at startup (in the background). |
| `stuck_refresh_cancel_after` | `3600` | Seconds a refresh session may run, while another refresh is blocked behind it, before it is cancelled (1 hour). `0` never cancels. |

**Startup refresh.** A full refresh of a rollup stack can take minutes on a large database (the monthly view is usually the slowest), so it runs only when it is needed, and never on the startup path.

- **When it runs.** At startup the bridge checks each stack (the shared narrow rollups, and each protocol's own rollups). If its views already exist and match the configured buckets, the full refresh is skipped: they are kept current by the periodic refresh and by TimescaleDB's own refresh policies. A stack is fully refreshed when its views were just created or rebuilt (they are empty), when checking or creating them failed, or when `full_refresh_on_startup = true`. The log says `already exist and match config: skipping the startup full refresh` when it is skipped.
- **Where it runs.** A refresh that is needed is queued and performed one stack after another by a separate thread (`RollupInitialRefreshThread`), so scraping and the web UI start as soon as the views and policies exist, and the flush worker is not paused while it runs. Until it finishes, the rollup views may lag behind the raw tables; raw-table queries are unaffected. The periodic refresh waits for it so the two never refresh the same view at once. The log shows `Initial full refresh of ... rollups queued` and `Background initial rollup refresh (...) finished in ...s`. A refresh that fails is logged, and the periodic refresh covers only each view's recent window afterwards, so use **Refresh Now** or **Force Rebuild** (section 4.6) if older history needs it.
- **What is skipped.** Changes older than each view's window (3 hours, 3 days, 3 weeks and 3 months for hourly, daily, weekly and monthly) that were never refreshed are not picked up by a skipped startup refresh. A restart used to catch them as a side effect. If you import or backfill old data, use **Refresh Now** or **Force Rebuild**, or set `full_refresh_on_startup = true` to restore the old behavior.
- **Admin screen.** *Startup rollup refresh* in the Bridge Health panel shows *Running in background* while it is in progress. Avoid **Rebuild Rollup Views** until it reads *Idle*: TimescaleDB refuses two refreshes of the same view at once.

**Blocked and stuck refreshes.** A view cannot be refreshed while another refresh of the same view is still running. When that happens the bridge skips that view for the cycle, still refreshes all the others, and looks again after 5 minutes instead of waiting the full `auto_refresh_interval`. The log shows a warning for the first two cycles, one error on the third (and again every hour while it lasts) and an info line when the view recovers. The error names what is running in the database, one session per entry, for example:

```text
Refresh of 'monthly_rollup_narrow' was skipped this cycle (3 in a row): another refresh of the same view is still running. The other views were refreshed. Refresh session(s) running: pid=2902 application_name='Refresh Continuous Aggregate Policy [1012]' state=active wait_event=Lock/relation age=47.0h.
```

While a view is blocked, any refresh session that has been running longer than `stuck_refresh_cancel_after` is cancelled with `pg_cancel_backend`, and logged as an error with the same details. A session still running at the next check is ended with `pg_terminate_backend`. TimescaleDB's own refresh policy job simply runs again on its schedule. A normal full refresh of the largest view takes minutes, so the 1 hour default leaves a wide margin; set `0` to only report and never cancel. The database user must own the session, belong to the `pg_signal_backend` role, or be a superuser; otherwise the error line says the cancel failed.

If the error says no refresh session is running, the block is not a live session: it is left over from a refresh that was interrupted (for example by restarting the container mid-refresh), and nothing the bridge can safely do clears it. Restarting or upgrading TimescaleDB does. TimescaleDB 2.22.1 fixed interrupted refreshes leaving such state behind.

The bucket sizes and refresh-policy offsets are set in the code, not in `config.cfg`:

| View | Bucket | Refresh-policy start offset |
| --- | --- | --- |
| hourly | 1 hour | 3 hours |
| daily | 1 day | 3 days |
| weekly | 1 week | 3 weeks |
| monthly | 1 month | 3 months |

The refresh policy runs once per bucket. Its end offset is one bucket, and its schedule is anchored at `2000-01-01 00:00:00+00`.

**Rollup view chunk sizing.** Each view also gets its own chunk and compress-after intervals. The static defaults are hourly 1 day / 3 days, daily 7 days / 2 weeks, weekly 1 month / 2 months and monthly 4 months / 6 months. With dynamic sizing on, they are scaled down by a factor that depends on the view's modelled rows per day (the number of device-and-metric series times buckets per day): a factor of 1 up to 10,000 rows/day, 0.5 up to 50,000, 0.25 up to 200,000, 0.125 up to 800,000 and 0.0625 above that. Most deployments stay in Group 1, so the static defaults apply.

---

## 4. Database Schemas

  ! [Timescale DB Architecture](../../../documentation/architecture/mermaid-diagrams.md#timescaledb-telemetry-schema-created-by-timescaledb-bridge)

### 4.1 Narrow Table

`device_metrics_narrow` holds one row per metric per timestamp, for every protocol, including those too large for a wide table.

| Column | Description |
| --- | --- |
| m_time | Timestamp of the reading (the bridge's clock when the reading was received) |
| device_info_id | Device identifier ID |
| metric_name | Metric name (SQL-safe form) |
| metric_value | Numeric metric value. Booleans are stored as 1/0. A text-only metric stores 0. An enum metric stores its numeric code. |
| metric_ascii | Text value of a text metric, or the description of an enum metric. NULL for plain numeric metrics. |

`(m_time, device_info_id, metric_name)` is unique. A second row for the same combination is ignored rather than raising an error.

**Enum metrics.** A metric with a code-to-description mapping is stored as a single narrow row: the code in `metric_value` and its description in `metric_ascii`. The separate `<metric>_desc` value the scraper produces is folded into that row and gets no row of its own.

#### Narrow Table Benefits

- Ideal for Grafana
- Flexible schema
- Efficient aggregation

### 4.2 Wide Table (If Less than 160 metrics chosen via the MPG variable filters)

`device_metrics_wide__<protocol>` holds one row per device per reading, with one column per metric. Each protocol has its own wide table. A protocol with 160 or more metrics has none and is stored in the narrow table only.

| Column | Description |
| --- | --- |
| m_time | Timestamp of the reading |
| device_info_id | Device identifier ID |
| inverter_power | Example metric |
| grid_voltage | Example metric |
| panel_voltage | Example metric |
| etc. | etc. |

- Each metric column has the type declared for it in `metric_catalog` (for example `DOUBLE PRECISION`, `SMALLINT`, `BOOLEAN` or `TEXT`).
- The type is chosen for the value the decoder **actually emits**, not just for the register's declared data type. A register's data
  type says how its bytes are read, but decoding continues: `unit_mod` and `Offset` are applied (or, when present, a `High_Low` formula
  replaces them), and a `Context` formula can rescale again. A `USHORT` register with unit `1` and `High_Low: x?(0,1000]->x/1000`
  (a power factor) therefore produces fractions, so it gets a `DOUBLE PRECISION` column instead of the integer column its declared
  type would map to. An integer column is only used when every stage provably keeps the value a whole number; if that cannot be
  proven (true division, a fractional constant, a `{name}` placeholder, a negative `Context` range) the column is `DOUBLE PRECISION`.
  An existing integer column for such a register is widened at startup when the database allows it; values already stored in it were
  truncated by the old column type and cannot be recovered.
- **Power factor columns (`pf`, `pf_s`, `pf_t`) in existing installs stay integer unless you widen them by hand.** In the EG4 and
  LuxPower maps these decode to a fraction only when the matching holding register's power factor setting has been changed from its
  default. At the default the inverter reports a whole number, so the integer history already stored is correct, and most installs never
  change that setting. New installs get a `DOUBLE PRECISION` column from the start. If you do change the setting and want fractional
  power factors stored in an existing wide table, widen the column yourself (change the table name to match your protocol, and
  repeat for `pf_s` and `pf_t` if you use them):

  ```sql
  ALTER TABLE device_metrics_wide__eg4_18kpv ALTER COLUMN pf TYPE double precision;
  ```

  Values already stored are kept as they are; only new readings keep their fractions. MPG tries this same change itself at startup. It
  logs a warning that it is attempting to migrate the column, then, if the database refuses, an error beginning "Could not migrate
  column" that ends "until this is resolved manually". The database typically refuses when wide rollup views read the column or it
  lives in compressed chunks. The column then simply stays an integer type with no other effect, and the same refusal applies to your
  own ALTER until the rollup views and compressed chunks are out of the way, so take a backup first. Installs that store the protocol
  only in the shared narrow table (more than 160 metrics) are not affected: that table already stores floats.
- An enum metric has two columns: the numeric code under the metric's name, and a `<metric>_desc` TEXT column holding the description.
- A reading is written with a plain `INSERT`. A column with no value in that reading is stored as NULL.
- Columns are created automatically for the metrics in the current variable mask when the gateway loads or reloads.

#### Wide Table Benefits

- Faster inserts
- Easier CSV/SQL exports

#### Wide Table Column Deletion

Which metrics MPG collects is controlled by the scraper's variable mask / screen settings, described in the MPG readme. **Delete Columns** does not stop a metric from being scraped; it only drops the matching column and its stored history from the wide table. The two steps must therefore be done in this order:

1. **Remove the metric from the scrape.** Clear it in the scraper's mask / screen settings and use **Commit All Changes**. The gateway reloads and the metric is no longer read.
2. **Delete its column.** Open **Timescale DB → Delete Columns**. Columns the current mask / screen no longer produces are highlighted in red and marked as not scraped. Tick them, stage the change and commit.

![Timescale Delete](../../../classes/WebServer/static/screenshots/timescale_delete.png)

**Red is a hint, not a lock.** The screen lists every column in the wide table, and it lets you tick a column that is still being scraped. Only protected columns (`m_time`, `device_info_id`) and a selection that would leave the table with no metric columns are refused. Take care to delete only red columns. If no scraper is currently connected, nothing is highlighted and every column looks the same.

What happens if the order is wrong:

| Situation | Effect |
| --- | --- |
| **Metric removed from the scrape, column not deleted** | Every write to that wide table logs a warning that the column is missing from the scrape data and suggests deleting it. The wide row is still written, with NULL in that column, so no data is lost. The column only wastes space and adds log noise until it is deleted. |
| **Column deleted while the metric is still scraped** | The wide table has no column for the incoming metric, so the **entire reading is dropped for that cycle, both narrow and wide**, and this repeats every cycle. The log shows *Database schema is still missing columns after resync* followed by *Fatal Flush Worker Crash* (the worker keeps running). Remove the metric from the scrape, or restore it by reloading the gateway with the metric still in the mask (which recreates the column, empty), to stop the loss. |

A column deletion cannot be undone: it drops the column for every device and every timestamp. After the drop, MPG rebuilds that protocol's rollup views, indexes and compression and retention policies. Writes are paused, and queued in memory, while it runs. Delete Columns affects only the wide table. Old rows for the removed metric remain in the narrow table until you delete them with Metrics Edit (select the narrow table itself: the wide column no longer exists, so a wide-table edit cannot reach them).

> **Note:** Delete Columns changes a wide table's *shape* — it drops a column outright, for every device and every timestamp. To correct or remove specific *values* (e.g. a bad reading from a sensor fault, or data captured during a known test/outage) for one device over a chosen time range without touching the schema, use **Metrics Edit** instead — see section 4.5 below.

### 4.3 Device Info Table

One row per scraper transport section. The `transport` value (the `[transport.<name>]` section name in `config.cfg`) is what makes a device unique, so **renaming a scraper section creates a new device**. The other descriptive fields are refreshed from the scraper's settings the first time the bridge writes for that device after it starts.

| Column | Description |
| --- | --- |
| device_info_id | Device Identifier ID |
| transport | Scraper transport section name. **Unique**; identifies the device. |
| protocol_id | Foreign key to `protocol_registry` for the scraper's protocol |
| device_identifier | Device or Inverter Identifier |
| device_serial_number | Device or Inverter Serial Number |
| device_name | Device or Inverter Informal Name |
| device_manufacturer | Device or Inverter Manufacturer |
| device_model | Device or Inverter Model |
| device_firmware | Device or Inverter Firmware |
| device_location | Device or Inverter Location |
| metric_count | Number of metrics in the device's write payload. Used to estimate load for dynamic chunk sizing. |
| created_at / updated_at | Row created / last refreshed |

### 4.4 Metric Catalog

The protocol tables work together: `protocol_registry` has one row per protocol (its name, the name of its wide table or NULL for a narrow-only protocol, its metric count, and whether rollups are enabled and fully set up). `device_info` has one row per scraper. `metric_catalog` below has one row per metric.

`metric_catalog` holds one row per metric per protocol — the record of every metric a protocol has ever reported, and, for a wide-table protocol, which column it lives in. Metrics Edit's and Wide Table Column Deletion's own column lists are read from here, and this is also the table those two screens' whitelist checks validate a column name against before it's ever used to build SQL.

| Column | Description |
| --- | --- |
| catalog_id | Metric unique ID (primary key) |
| protocol_id | Foreign key to `protocol_registry` — which protocol this metric belongs to |
| metric_name | Metric name as reported by the protocol/scraper |
| clean_column_name | `metric_name` sanitized into a valid SQL column name (wide tables only — this is the actual column name on the protocol's wide table) |
| data_type | Column's declared Postgres type, e.g. `DOUBLE PRECISION`, `SMALLINT`, `BOOLEAN`, `TEXT` (default `DOUBLE PRECISION`) |
| unit_mod | Optional unit-conversion multiplier applied to the raw value before it's stored |
| created_at | Row created (or last updated) date |
| notes | Free-text description of the metric |

`(protocol_id, metric_name)` and `(protocol_id, clean_column_name)` are each unique, so the same metric name can exist under different protocols, and two protocols can independently use the same column name on their own wide tables.

Here is a screen shot of how the schema looks in PGadmin.  The tables reside in the public folder.

![PGAdmin for TimescaleDB](pgAdminImage.png)

---

### 4.5 Metrics Edit — Editing or Deleting Historical Metric Values

The **Timescale DB → Metrics Edit** admin screen lets an administrator correct or remove specific metric *values* — for one device, over a chosen date/time range — on either the shared narrow table or a wide table, without changing either table's schema. This is the tool to reach for when a sensor fault, a mis-wired input, a device test, or a known outage window put bad or unwanted values into the database and you want them fixed or cleared, as opposed to Wide Table Column Deletion (section 4.2), which permanently drops an entire metric column, table-wide, for every device and timestamp.

> **Every sample lives in two tables.** Live data is written to the narrow table *and*, when the protocol has one, to its wide table. A wide-table edit on its own would leave the narrow copy, and the narrow rollups built from it, serving the old value. So when you select a wide table the screen offers **Also apply to the shared narrow table**, ticked by default: committing then runs the same edit against `device_metrics_narrow` too. Untick it to change the wide table only. Selecting the narrow table edits the narrow table only; it has no matching option for the wide table.

![Timescale Metrics Edit](../../../classes/WebServer/static/screenshots/timescale_metrics_edit.png)

#### Using the Metrics Edit Screen

1. Open **Timescale DB → Metrics Edit** from the admin menu.
2. Pick a **table** on the left — either the shared `device_metrics_narrow` table, or one wide-table protocol.
3. Pick the **device** whose data you want to edit. Only devices that already have at least one row in the selected table are listed, so a device that has only ever written to the narrow table will not appear when a wide table is selected, and vice versa.
4. Pick the **field** to target from the dropdown — **one field per edit**. For a wide table the list is the protocol's metric columns, shown with their declared data type. For the narrow table it is the distinct metric names already recorded for the chosen device. Only one field is allowed because a single replacement value is applied to whatever is selected, and different metrics can have different types (for example an `INTEGER` and a `BOOLEAN`). To change several metrics, stage one edit per metric.
5. Pick a **start** and **end** date/time for the range to affect (see "Entering the Time Range" below). Both ends are inclusive. The range is interpreted in the same timezone the bridge stamps rows with: the machine's local timezone, or UTC when `use_utc_timestamp = True` (see section 6.5).
6. Choose an **action**:
   - **Delete value(s)** — clears the selected field over the range.
   - **Set value** — overwrites the selected field with a replacement value you enter.
7. For a wide table, decide whether to leave **Also apply to the shared narrow table** ticked (the default). See "Narrow Companion Edit" below. The option is hidden when the narrow table itself is selected.
8. Click **Preview** to see how many rows match and a sample of their current values (up to the 25 most recent matching rows) before changing anything. Preview is a plain read: it does not lock, pause, or decompress anything. For a wide table the count is the number of rows for that device in the range, whether or not the selected column currently holds a value in each of them. With the narrow companion ticked, Preview adds a second line with the number of `device_metrics_narrow` rows that would also be changed. **Click any row in the sample to set both Start and End to that row's second**: the quickest way to target a single bad reading. Then continue to the next step.
9. Click **Add to Staged Changes** and confirm the browser prompt. The value is validated first (see "Value Type Validation"); an invalid value is rejected at this step and nothing is staged.
10. Use the **Commit All Changes** button in the header to apply every staged Metrics Edit (and any staged Delete Columns changes) at once. Nothing is written to TimescaleDB before this step. Staged edits can be reviewed and individually removed from the Staged Changes list, or abandoned entirely with **Discard Changes**.

#### Entering the Time Range

The Start and End boxes use one compact format: `YYYY-MM-DD  HH:MM:SS` on a 24-hour clock, for example `2026-10-17  20:05:55`, with two spaces between the date and the time. You can type a value directly (a single space between date and time is accepted too) or click the box to open a calendar with hour, minute and second fields. A time entered without seconds is taken as `:00`.

- **Picking only a day** (no time) gives `00:00:00` for Start and `23:59:59` for End, so a single date selects the whole day.
- **Whole seconds, inclusive of the End second.** Stored timestamps carry microseconds (for example `20:05:49.810365`), but the boxes only hold whole seconds. Start is taken at the beginning of the second shown and End at the very end of its second (`:49.999999`). Setting Start and End to the same second therefore selects every row stamped within that second, which is what you want for a single sample. This is also what clicking a Preview row does.
- **Preview times use the same format** (`2026-10-17  20:05:49`, whole seconds) and the same timezone the boxes are read in, so a time you see in the list is exactly what you would type into Start or End.

The picker is the Flatpickr library, vendored with the Admin UI so it works without internet access. If it fails to load, the boxes still work as plain text fields.

#### Narrow Companion Edit

When you select a wide table, **Also apply to the shared narrow table** (ticked by default) stages the edit together with a matching edit of `device_metrics_narrow`: the same device, the same field name, the same time range and the same action. The writer stores each metric under the same name in both tables, so no mapping is needed.

- **Delete** removes the matching narrow rows outright, where the wide edit sets the column to `NULL`. Both tables then agree that the value is gone.
- **Set Value** writes the replacement to the narrow row's `metric_value` or `metric_ascii`, converted from the wide column's declared type the same way the live writer would store it: numeric types become a number, `BOOLEAN` becomes `1` or `0`, and `TEXT` stays text. The type comes from the wide column, not from what the narrow rows currently hold.
- **Rollups.** Committing refreshes the rollup views of both stacks over the edited range: the protocol's own wide rollups for the wide edit, and the shared narrow rollups for the companion.
- **Staged Changes** lists the edit with `+ device_metrics_narrow` under its table name, and the browser confirmation names both tables.
- **Preview** counts the narrow rows that will be touched, so a mismatch (for example no narrow rows in that range) is visible before you stage anything.

Untick the box to change the wide table only, for example to correct a value in the wide copy while leaving the narrow history as it was recorded.

#### Staging

Each press of **Add to Staged Changes** stores one complete edit request: table, device, field, time range, action, replacement value, and whether the narrow companion is included. Several edits can be staged before a commit, even against the same table and device, and they are applied in the order they were staged.

Staged edits are held in memory by the running MPG web server. They are not written to `config.cfg`, to the SQLite staging database, or to TimescaleDB. They survive navigating between admin pages, but are lost if MPG is restarted before you commit.

#### Narrow vs. Wide Behavior

The two table shapes require slightly different semantics for "delete," since a narrow row holds a single metric while a wide row holds every metric for that device/timestamp:

| Table | Delete | Set Value |
| --- | --- | --- |
| Narrow (`device_metrics_narrow`) | Removes the matching `(m_time, device_info_id, metric_name)` rows outright | Numeric metric: sets `metric_value` and clears `metric_ascii`. Text metric: sets `metric_ascii` and sets `metric_value` to `0`. |
| Wide (`device_metrics_wide__*`) | Sets the selected column to `NULL` for every row of that device in the range — the row itself can't be removed, since it also holds every other metric recorded at that timestamp | Overwrites the selected column in place for every row of that device in the range |

Metrics Edit only ever changes rows that already exist. It never inserts a row and never adds or drops a column.

#### Value Type Validation

A replacement value entered for **Set Value** is checked against the field's type before it is staged, and checked again at commit time, because a column's type or existence can change in between (for example, a Delete Columns change committed in the meantime):

- **Wide table columns** are checked against their declared `metric_catalog.data_type`. An `INTEGER`, `SMALLINT` or `BIGINT` column rejects non-whole numbers and out-of-range values, a `BOOLEAN` column accepts `true`/`false`, `t`/`f`, `1`/`0`, `yes`/`no` and `on`/`off`, and a `TEXT` column accepts anything.
- **Narrow table metrics** have no fixed declared type (every metric shares the same `metric_value`/`metric_ascii` pair), so the screen infers numeric vs. text from what is already recorded for that device and metric: if any existing row has `metric_ascii` populated the metric is treated as text, otherwise as numeric. A metric with no existing rows defaults to numeric. A numeric metric only accepts a value that parses as a number.

- **The narrow companion of a wide edit** is validated against the wide column's declared type, and is refused at staging if the selected column cannot be given a single consistent narrow value.

An invalid value is rejected immediately, with a clear error, rather than only surfacing when Commit All Changes is pressed.

#### Enum Metrics

A metric with a code-to-description mapping keeps its numeric code and its description together, and Metrics Edit can only change them one half at a time:

- In the **narrow** table both live in one row (`metric_value` holds the code and `metric_ascii` the description). Because `metric_ascii` is populated, the screen treats the metric as text, so **Set Value** replaces the description with the text you enter and sets `metric_value` to 0. That produces a code and description combination the scraper would never write.
- In a **wide** table the code column and its `<metric>_desc` column are separate fields, and **Set Value** changes only the one you select, so the pair can be left inconsistent unless you edit both.

With the narrow companion ticked, **Set Value** on a wide enum code column also rewrites the matching narrow rows as a plain number, which clears the description stored alongside the code in those rows.

To remove bad enum readings, use **Delete value(s)** rather than Set Value. With the narrow companion ticked, Delete removes each narrow row whole, code and description together.

#### What Happens on Commit

**Commit All Changes** applies pending work in this order: configuration changes, staged Delete Columns changes, staged Metrics Edit changes, then staged InfluxDB edits. Each staged Metrics Edit is then run on its own, in staging order:

1. The bridge's flush worker is paused. Live readings keep arriving and are queued, and the worker writes them as soon as the edit finishes, so no data is lost.
2. Any compression job configured for the affected table is paused, and only the chunks overlapping the edited time range are decompressed. Chunks elsewhere are left compressed, since the edit never writes outside the range.
3. The `UPDATE`/`DELETE` runs in a single transaction under the same schema locks used for structural changes, so it can't race a concurrent Delete Columns commit against the same table.
4. The four rollup views (hourly, daily, weekly, monthly) for that table's own stack are refreshed over the edited range, so pre-aggregated rollups reflect the correction instead of continuing to serve the old numbers. If the range is narrower than a view's bucket (for example a few minutes against a weekly bucket), the refresh window is widened to whole buckets.
5. The flush worker and the compression job are resumed, whether or not the edit succeeded. The chunks that were decompressed are compressed again later by the normal compression policy.
6. **If the narrow companion was ticked**, steps 1 to 5 are then repeated for `device_metrics_narrow`, with its own transaction and its own (shared narrow) rollup refresh. The wide edit always runs first.

```mermaid
sequenceDiagram
    autonumber
    participant Admin
    participant UI as Metrics Edit screen
    participant Stage as In-memory staging
    participant Bridge as timescaledb bridge
    participant DB as TimescaleDB

    Admin->>UI: Pick table, device, field, range, action
    Admin->>UI: Wide table - leave "Also apply to narrow" ticked (default) or untick
    UI->>DB: Preview (read-only count + sample, plus narrow row count)
    Admin->>UI: Optionally click a preview row to set Start and End
    Admin->>UI: Add to Staged Changes
    UI->>Bridge: Validate value against field type (and narrow companion)
    Bridge-->>UI: OK, or error (nothing staged)
    UI->>Stage: Store edit
    Admin->>UI: Commit All Changes
    loop Each staged edit, in order
        Bridge->>Bridge: Re-validate, pause flush worker
        Bridge->>DB: Pause compression job, decompress chunks in range
        Bridge->>DB: UPDATE or DELETE, one transaction, schema lock held
        Bridge->>DB: Refresh 4 rollup views over the range
        Bridge->>Bridge: Resume compression job and flush worker
        opt Narrow companion ticked (wide edits)
            Bridge->>Bridge: Pause flush worker again
            Bridge->>DB: Pause compression job, decompress narrow chunks in range
            Bridge->>DB: DELETE or UPDATE on device_metrics_narrow, one transaction
            Bridge->>DB: Refresh 4 narrow rollup views over the range
            Bridge->>Bridge: Resume compression job and flush worker
        end
        Bridge->>Stage: Remove the applied edit
    end
```

**If something fails.** A failure while applying an edit stops the remaining edits and the commit reports an error. Edits that already completed are removed from staging, so they are not applied a second time; the edit that failed, and any after it, stay staged so the commit can be retried once the cause is fixed. A common cause is a staged Delete Columns change that removed the column a later staged edit targets: the edit is re-validated at commit and refused. If only the rollup refresh in step 4 fails, the edit itself has already been applied; the failure is written to the log as a warning. Run **Rebuild Rollup Views** (section 4.6) to bring the rollups back in line.

A wide edit and its narrow companion are two separate transactions, not one. If the narrow step fails after the wide step succeeded, the wide table is already changed and the whole entry stays staged; pressing Commit again repeats both steps, which is safe because Delete and Set Value give the same result when run twice.

No row data outside the selected device, field, and time range is ever touched.

### 4.6  Rebuilds:  Compression and Rollups

#### Rebuild Compression

The **Timescale DB → Rebuild Compression** admin screen decompresses and recompresses every already-compressed chunk of a raw table (narrow or wide) and its four rollup views, in place, against whatever compression settings are configured **right now**. It never touches a view's definition and never adds, removes, or modifies a single row of data — this is purely a rewrite of how existing rows are stored on disk.

You need this after a change that alters a table's physical layout but doesn't retroactively apply to data already compressed:

- Changing `compress_segmentby` / `compress_orderby` in `hypertable_defaults` — new chunks pick up the change automatically, but chunks compressed under the old settings won't until they're rewritten.
- Running **Wide Table Column Deletion** — dropping a column requires decompressing every currently-compressed chunk of that wide table first (`ALTER TABLE ... DROP COLUMN` can't run against a compressed one), so the whole table is left decompressed afterward. It stays that size on disk, without the dropped column's old data taking any extra room, until the next scheduled compression pass or a manual **Rebuild Compression** rewrites it under the current (now-smaller) column list.
- After a **Metrics Edit** (section 4.5) or a **Timeshift Data** import (section 4.7) — both decompress only the chunks that overlap the range they touched, not the whole table, since neither one writes outside that range or changes the column layout. Those chunks are recompressed the same way, by the normal schedule or by running Rebuild Compression sooner for that group.

**Watching a long rebuild.** The thermometer beside "Current Compression Inventory" is weighted by each table's size, so on a large table one chunk can move it by less than a pixel. Next to it the page shows a plain readout — for example `12 of 281 chunks · 4.3% · 2:31` — that updates after every chunk, with "Planning…" until the first chunk finishes (the planning pass and the first chunk's rewrite happen before the first update). The log records the same thing: a start line (chunk and table counts), one line per chunk (`[12/281, 4.3%] '<table>' chunk '<name>' rewritten in 3.1s`, or `FAILED`) and a finish line with the total time. A chunk that is still being rewritten is visible in the database as an active `convert_to_rowstore` / `convert_to_columnstore` statement in `pg_stat_activity`. After a table's last chunk the thermometer pauses at that table's share while its maintenance step runs (see *Reindex and Vacuum* below); the log records it as one `maintenance done` line per table.

![Timescale Rebuild Compression](../../../classes/WebServer/static/screenshots/timescale_rebuild_compression.png)

##### Using the Rebuild Compression Screen

1. Open **Timescale DB → Rebuild Compression** from the admin menu.
2. Check the group(s) to rebuild — the shared narrow stack, and/or one or more wide-table protocols. **Select all** / **Select none** are provided for convenience.
3. Click **Rebuild Compression**. You'll be asked to confirm, since this touches every compressed chunk in the selected group(s) — the operation itself is safe (no data is lost), but it can take a while on a large table.
4. Progress streams live as chunks are rewritten, with a single progress bar covering every selected group.
5. When finished, each group (and each table within it — the raw table plus its hourly/daily/weekly/monthly rollup views) reports its size before and after, and the percentage reduced.

##### What Gets Touched

For each selected group, every table in its stack — the raw narrow/wide table, plus its hourly, daily, weekly, and monthly rollup views — is checked for compressed chunks. Only chunks TimescaleDB already reports as compressed are touched; the newest chunk(s), still inside their `compress_after` window and not yet compressed by the background policy, are left alone. Each touched chunk is converted back to the rowstore (decompressed) and immediately converted to the columnstore again (recompressed) against the hypertable's current compression settings.

##### Reindex and Vacuum

Decompressing and recompressing a chunk deletes and re-inserts every row in it, which leaves dead rows and bloated indexes behind and leaves the planner statistics describing the old layout. So once a table's chunks have been rewritten, the rebuild finishes that table with:

1. **`REINDEX TABLE CONCURRENTLY`** on each rewritten chunk, one chunk at a time. This runs per chunk rather than on the hypertable because TimescaleDB does not support `REINDEX ... CONCURRENTLY` on a hypertable — it silently falls back to a plain `REINDEX` that locks every chunk exclusively and would stall ingestion. A chunk is an ordinary PostgreSQL table, so the concurrent form works on it and only blocks writes briefly.
2. **`VACUUM (ANALYZE)`** on the table (for a rollup view, on the hypertable that stores its data), which reclaims the dead space and refreshes the statistics.

Both statements cannot run inside a transaction, so they use their own autocommit connection. They are best-effort, like the chunk rewrite itself: a failure (for example a lock conflict, or a chunk dropped by retention mid-run) is logged as a warning and does not stop the rest of the run or change the chunk results. A table whose chunks all failed to rewrite is skipped. The "size after" figure is taken after this step, so it includes the space the vacuum reclaimed.

##### Rollup Progress and Results

Progress is weighted by each table's on-disk byte size rather than by a simple chunk count, since chunk counts aren't comparable across a group's members — a rollup view routinely has several times as many chunks as its raw table for the same span of time, while the raw table's individual chunks are much larger. Splitting each table's own known size evenly across its own chunks gives a progress bar that advances smoothly instead of racing through one table and stalling on another.

Each table's scheduled compression job is paused only while that table's own chunks are being rewritten, and is always resumed afterward, whether or not every chunk succeeded. Every chunk is attempted independently — one chunk failing to decompress or recompress (for example, due to a momentary lock conflict) does not stop the rest of that table, the rest of its group, or any other selected group.

#### Rebuild Rollup Views

The **Timescale DB → Rebuild Rollup Views** admin screen manages the four-tier continuous aggregate rollups (hourly → daily → weekly → monthly) built on top of the narrow table and each wide table. Each tier is materialized from the one below it, so the whole hourly/daily/weekly/monthly stack for a given source table is always treated as a single unit — there's no way to rebuild or refresh just one tier in isolation without risking it being built against a stale or mismatched source.

![Timescale Rebuild Rollups](../../../classes/WebServer/static/screenshots/timescale_rebuild_rollups.png)

##### Using the Rebuild Rollup Views Screen

1. Open **Timescale DB → Rebuild Rollup Views** from the admin menu.
2. Check the group(s) to act on — the shared narrow stack, and/or one or more wide-table protocols. **Select all** / **Select none** are provided for convenience.
3. Choose one of the three actions below. **Force Rebuild** asks for confirmation first, since it always drops and recreates every selected group's views regardless of whether anything looks wrong.
4. Progress streams live as each group (or, for **Refresh Now**, each individual view) is processed.
5. When finished, the screen reports each group's/view's outcome, including whether it was actually changed or left as-is.

##### The Three Actions

| Action | What It Does | When To Use It |
| --- | --- | --- |
| **Refresh Now** | Pulls the latest raw data into each selected view's *existing* definition (`CALL refresh_continuous_aggregate`) — the same thing the background refresh policy does on its own schedule, so it only covers each view's recent window (by default 3 hours, 3 days, 3 weeks and 3 months for hourly, daily, weekly and monthly). Never drops or recreates a view. | Routine catch-up between scheduled refreshes, or after a **Timeshift Data** import (section 4.7) into that recent window. **Metrics Edit** already refreshes the rollups for its own edited range, so it doesn't need this. |
| **Rebuild Rollups** | Purges and fully re-materializes a selected group's whole rollup stack, but only for groups that actually need it — a missing view, or one whose bucket configuration no longer matches `config.cfg`. A group that already checks out is left untouched. | After changing rollup bucket/backfill settings, or after wide-table columns changed via **Delete Columns** and the rollups look out of sync. |
| **Force Rebuild** | Purges and fully re-materializes every selected group's whole stack unconditionally, regardless of whether it looked out of date. | When you suspect drift or corruption the normal check wouldn't catch, or you simply want a guaranteed clean rebuild. Also the way to bring the rollups up to date after a **Timeshift Data** import into an older date range (section 4.7). |

##### Why Whole Stacks, Not Individual Views

The daily rollup is built from the hourly rollup, the weekly rollup from the daily, and the monthly rollup from the weekly. Because of that hierarchy, rebuilding or force-rebuilding always operates at the level of a whole source-table stack (the shared narrow stack, or one wide-table protocol) — never an individual hourly/daily/weekly/monthly view on its own — so a rebuilt tier is never left pointing at a stale or mismatched layer beneath it. **Refresh Now** is the exception: since it never drops or recreates anything, it can and does report progress per individual view.

##### Progress and Results

**Rebuild Rollups** and **Force Rebuild** report progress per group, since each one delegates to the same internal setup routine the bridge uses on startup/reconnect, which rebuilds its whole stack as a single step. **Refresh Now** reports progress per individual view, since it already loops over each one independently. In every case, each group or view is attempted on its own — one failure doesn't block the rest of the selection from completing.

### 4.7 Timeshift Data — Exporting, Shifting and Importing Historical Data

The **Timescale DB → Timeshift Data** admin screen (`/pages/timeshift-data?version=timescale`) moves a block of historical data through a CSV file, optionally shifting every timestamp by a fixed amount on the way. It has two uses:

- **Export** a device's date range from a narrow or wide table as a CSV, with the timestamps shifted to a different start time if you want. This is how you copy a known-good day onto another day, or take data out for editing in a spreadsheet.
- **Import** a CSV back in, again with an optional shift. The CSV can be one this same screen exported (optionally edited in a spreadsheet first), or a spreadsheet downloaded from the EG4 monitoring website. The EG4 option is offered only when at least one `eg4_*` protocol is configured on the gateway.

The same screen also serves InfluxDB v1 and v3; a toggle at the top of the page switches between the destinations that have a connected bridge. This section describes what happens for TimescaleDB. See the [InfluxDB documentation](../InfluxDB/influxdb.md) for the others.

**Timeshift Data does not use the staging and Commit All Changes flow** that Delete Columns and Metrics Edit use. Export reads the range in windows (one day at a time for TimescaleDB) into a temporary file and then hands you the CSV, Preview is read-only, and **Import writes to the database as soon as you confirm the dialog**. Export and Import both show a progress thermometer (the same style as Rebuild Compression) with a step count, percentage and elapsed time.

#### Settings Common to Export and Import

- **Table** — the shared narrow table, or one protocol's wide table. A protocol only appears as a wide table once it has one.
- **Device** — the device every row in this export or import belongs to. As on the Metrics Edit screen, only devices that already have at least one row in the selected table are listed, so you cannot import into a table for a device that has no rows there yet.
- **Local Machine Timezone** — preselected to the bridge's configured timezone. It is used to interpret the Source Start, Source End and Target Start fields you type, and to interpret timestamps in an EG4 spreadsheet, which are naive local times.
- **Metric Match Confidence Threshold** — how closely an EG4 column name must match a database field name before it is pre-filled in the Field Matchup table (default `0.85`). Not used for re-imported CSVs.
- **Allow float coercion** and **Delete existing points in target range first** are shown but disabled for TimescaleDB. Values written to a wide table are always coerced to the column's declared type, and existing data is never deleted by an import. Use Metrics Edit if you need to clear a range first.

#### How the Time Shift Is Calculated

You enter a **Source Start** and a **Target Start**. The shift is `Target Start − Source Start`, and that one amount is added to every timestamp. Leave the two equal for no shift.

The two times are compared as real instants (both converted to UTC first), so a shift across a daylight-saving change, such as a June source moved onto a January target, lands exactly where you asked rather than an hour off.

#### Export: Date Range to CSV

1. Choose the **Export** source option, then the table and device.
2. Enter a **Source Start** and **Source End**. Both ends are inclusive, and Source End is taken through the end of the second shown. The boxes take `YYYY-MM-DD  HH:MM:SS` (24-hour clock, two spaces between date and time, e.g. `2026-10-17  20:05:55`): type the value or pick it from the calendar popup. This is the same picker as Metrics Edit (see "Entering the Time Range" in section 4.5), and it is used for the Target Start and the import's Source Start as well.
3. Enter a **Target Start**, or leave it equal to Source Start for an unshifted copy.
4. Click **Export to CSV**. Your browser's Save dialog is where the file goes.

What the export does:

- It runs a read-only query for that device over the range. Nothing in the database changes.
- A **wide** table is exported as it is: one row per timestamp, one column per metric. A **narrow** table stores one row per metric per timestamp, so it is pivoted into the same wide shape: one row per distinct timestamp, one column per metric name seen in the range. Text metrics come from `metric_ascii`, numeric ones from `metric_value`. A narrow export and a wide export therefore produce files of the same shape, and either can be re-imported the same way.
- The first column is `time`. It holds the *shifted* timestamp, written in **UTC** as an ISO-8601 value without a timezone suffix. Empty database values (`NULL`) become blank cells.
- The file is named `<table>_<start date>_<end date>_vtimescale.csv`.

#### Import: EG4 Spreadsheet or Exported CSV

1. Choose **Import EG4 spreadsheet** or **Re-import an exported/edited CSV**, then the table and device.
2. Choose the **file** (`.csv`, `.xls` or `.xlsx`, up to 25 MB).
3. Enter **Source Start** and **Target Start**. For an EG4 upload, Source Start defaults to the earliest timestamp found in the file. For an exported CSV, if both boxes are empty, Source Start is filled with the first timestamp in the file.
4. Click **Upload & Scan Fields**. The file is parsed and held in memory on the MPG web server, and the **Field Matchup** table appears. The uploaded file is not saved to disk, and it is lost if MPG restarts.
5. Pick the **Time Column**. The page guesses one where it can.
6. Review the Field Matchup table (below) and adjust any row.
7. Click **Preview** to see how many rows would be written, anything that would be skipped (missing times, unmapped columns, type conflicts), and the first 10 rows with their shifted timestamps. Nothing is written. Use it to catch a wrong Time Column or an unmapped field before the real import.
8. Click **Import to TimescaleDB** and confirm the dialog. The rows are written immediately.

**Reading the file.** A workbook with several sheets is merged into one table joined on timestamp. Sheets covering different time ranges are stacked, and sheets with different columns for the same times are placed side by side. Where two sheets disagree about the same column at the same timestamp, the earlier sheet's value is kept and a warning names the sheets and columns. A sheet with no data or no recognizable time column is skipped and reported.

**Interpreting timestamps.** In an EG4 spreadsheet, times are naive *local* times, read in the Local Machine Timezone. In a re-imported CSV, naive times are read as **UTC**, which matches how the export writes them. Each time is converted to UTC and then the shift is added. Rows whose time is missing or unreadable are skipped and counted.

> **Shifting twice.** A CSV that was exported with a Target Start different from its Source Start already contains the shifted timestamps. When you re-import it, leave Source Start equal to Target Start unless you want the data shifted a second time.

**Field Matchup.** Each source column gets one row showing which database field it will be written to:

- For a **re-imported CSV**, columns are matched the same way as an EG4 file: a name that is a field of the chosen table matches at 100%, and a column below the confidence threshold starts with **Ignore** checked. This holds for a file exported from the InfluxDB Timeshift Data screen too.
- For an **EG4 spreadsheet**, column names rarely match, so each is fuzzy-matched against the table's existing fields. A match at or above the confidence threshold is pre-filled. A column below the threshold starts with **Ignore this column** ticked, because an EG4 export carries many columns MPG never records. You can un-tick Ignore and pick a field yourself.
- The target list is the wide table's existing columns, or, for the narrow table, the metric names already recorded for the selected device. A **+ New field…** entry, to create a new metric name, is offered for the narrow table only. A wide table cannot gain a column here, since that would need an `ALTER TABLE`, which this screen never runs; write a brand-new metric to the narrow table instead.
- The column you choose as the **Time Column** is used only for the timestamp and is never written as a value. A column literally named `time` or `measurement` starts with Ignore ticked.

**Cleaning values.** Each cell is normalized before it is written: hex text such as `0x1478` becomes an integer, `25%` becomes `25.0`, numeric text becomes an integer or float, and blank cells are dropped, so a blank never overwrites an existing value. For a wide table, each value must then fit its column's declared type (a fractional value into an `INTEGER` column, text into a numeric column, or a number outside an integer type's range does not). A value that does not fit is skipped and reported as a type conflict; it does not fail the import. Narrow-table values are not type-checked, because the narrow table has no per-metric type. Rows left with no values at all are skipped and counted.

#### What the Import Writes

The import connects directly to the TimescaleDB bridge and writes in one database transaction: either every row is written, or none is.

- **Narrow table.** Each value becomes one row in `device_metrics_narrow`, keyed on `(m_time, device_info_id, metric_name)`. Numbers, and booleans as `1`/`0`, go to `metric_value`; text goes to `metric_ascii` with `metric_value` set to `0`.
- **Wide table.** Each source row is written to the wide table keyed on `(m_time, device_info_id)`, and **the same values are also written to `device_metrics_narrow`**, using the column name as the metric name. The narrow table is the durable long-format record and the wide table is derived from it, so an import into a wide table keeps them consistent. The result message reports how many values were mirrored into the narrow table.
- **Overwrite, not skip.** Both writes are upserts. If a row already exists at the same timestamp for that device, the imported value replaces it. In a wide table only the columns you mapped and that had a value are changed; other columns at that timestamp keep what they had. If no row exists, one is created. This makes re-running the same import over the same range safe, but it also means an import overlapping live readings at identical timestamps replaces them. Existing rows in the target range that the file does not mention are left alone.
- **No queue, no backlog.** The import bypasses the live write path: it does not use the flush queue or the stale-data check, and nothing is saved to the persistent backlog. If the bridge is not connected to TimescaleDB, the import fails immediately with an error instead of being retried later.
- **Compression is handled, but more lightly than Metrics Edit.** A Timeshift import commonly targets an older range, which is often already compressed by the time an admin gets to it. Before writing, the import pauses the compression job (if any) and decompresses just the chunks overlapping the batch's own time range — on both the wide table (for a wide import) and `device_metrics_narrow` — the same range-scoped step Metrics Edit uses, and just as best-effort: a table with nothing to decompress simply no-ops. Unlike Metrics Edit, the import does **not** pause the flush worker or take the schema lock, so live ingestion continues normally while it runs. Decompressed chunks are recompressed later by the normal schedule, or immediately with Rebuild Compression (section 4.6). If the import fails part-way, the transaction rolls back and no rows are kept; the paused job is resumed regardless.
- **Rollups are not refreshed.** The hourly/daily/weekly/monthly rollup views do not know about imported rows until they are refreshed (see below).
- **Expect a wait, and a heads-up.** Decompressing the affected chunks and writing every value (a wide-table import writes each value twice — to the wide table and to the narrow table) can take several minutes for a large file. The page shows the same "this can take several minutes" banner as Commit All Changes, with a live clock and, after the first run, an estimate based on how long the previous import took; the confirmation dialog and the table picker also say when an import will be mirrored into the narrow table. The log records how long the prepare (decompress) step and the write step each took (`[Timeshift] TimescaleDB import: ...`), so you can see where the time went.
- **Skipped values are itemized.** A value that doesn't fit an existing wide column's type (for example `12.5` into an `INTEGER` column, text into a numeric column, or a number out of range) is skipped rather than failing the import. Preview and the result panel list every affected column with the skip count, the column's type, the first rejected value and the reason, and each is logged as a warning. The result panel turns amber when anything was skipped. Importing into the narrow table never skips for type reasons.
- **Round decimals into whole-number columns (on by default).** For a wide table, leave **Round decimal values to whole numbers for integer columns** ticked to round a fractional value (for example EG4's 175.4 kWh energy total) to the nearest whole number (halves away from zero) when its column is `SMALLINT`, `INTEGER` or `BIGINT`, instead of skipping it. It is ticked by default so a file with fractional values is not left with skipped values; untick it if you would rather skip them, since rounding is lossy. It only affects integer columns, and the same rounded values are mirrored into the narrow table. Text and out-of-range values are still skipped and listed; the result panel reports how many values were rounded per column.
- **One source column per destination field.** Field Matchup never pre-fills the same destination for two source columns (the best match wins; a runner-up takes its next-best free field only if it still clears the confidence threshold), and the suggestions are the same every time. If you pick the same destination for two columns by hand, Preview shows a red error and Import refuses, because the two would overwrite each other row by row. Source columns with no matching column in the table (for example PV2/PV3 totals when the table only has PV1) are left on Ignore.

```mermaid
flowchart TD
    A["Export: query device rows in Source Start - Source End"] --> B["Add Target Start - Source Start to each timestamp"]
    B --> C["Pivot narrow rows to one row per timestamp"]
    C --> D["CSV download: time in UTC, one column per metric"]

    E["Import: upload CSV or EG4 spreadsheet"] --> F["Parse and hold in memory, merge sheets"]
    F --> G["Field Matchup: map columns to fields"]
    G --> H["Preview: count and sample, nothing written"]
    H --> I["Confirm Import"]
    I --> J["Convert times to UTC, add the shift"]
    J --> K["Clean values, coerce to column type for wide tables"]
    K --> L{"Target table?"}
    L -- "Wide" --> M["Upsert wide row and mirror each value into narrow"]
    L -- "Narrow" --> N["Upsert narrow rows"]
    M --> O["One transaction commits"]
    N --> O
    O --> P["Rollup views still show old numbers until refreshed"]
```

#### After an Import: Refresh the Rollups

Live data reaches the rollup views through the scheduled background refresh. That refresh only looks back over each view's own window, which by default is 3 hours for hourly, 3 days for daily, 3 weeks for weekly and 3 months for monthly rollups. **Refresh Now** on the Rebuild Rollup Views screen (section 4.6) covers the same windows.

- If the shifted data landed **inside those windows**, the rollups catch up on their own at the next scheduled refresh, or immediately with **Refresh Now**.
- If it landed **further back**, neither will pick it up. Use **Force Rebuild** for the affected group (the shared narrow stack, and the wide-table protocol if you imported into one), which re-materializes every rollup tier from the raw data. Because a wide-table import also writes the narrow table, refresh both stacks.

Grafana panels that read the raw tables show imported data straight away. Only panels that read the rollup views need the refresh.

#### Import Results

After a successful import the screen reports the number of rows written (one per source row), the number of values mirrored into the narrow table for a wide-table import, rows skipped for a missing time or for having no usable values, columns left unmapped, and values skipped for a type conflict.

#### Copying a Date Range Between TimescaleDB and InfluxDB

A date range can be copied from one database to the other — **InfluxDB → TimescaleDB** or **TimescaleDB → InfluxDB** — with this screen's own export and re-import. It takes two steps with a CSV file in between. Both databases' Export writes the same file shape (a `time` column followed by one column per field or metric), so the file needs no conversion. The InfluxDB side of the same procedure is described in its own guide, under *Copying a Date Range Between InfluxDB and TimescaleDB*.

1. **Export from TimescaleDB.** Open **Timeshift Data** for TimescaleDB and choose **Export TimescaleDB range to CSV**. Pick the measurement or table (and the device), enter the **Source Start** and **Source End** of the range, and leave **Target Start equal to Source Start** so the timestamps are not shifted. Click **Export to CSV** and save the file. The export only reads; nothing in TimescaleDB changes.
2. **Re-import into InfluxDB.** (To copy the other way, export from InfluxDB and re-import into a TimescaleDB table, where you pick the **Table** and the **Device**.) Open **Timeshift Data** for InfluxDB (use the version toggle at the top of the page) and choose **Re-import an exported/edited CSV**. Pick the destination, which for InfluxDB is a **Measurement**, with the **Tags** panel filled in (including the `device_identifier` tag). Upload the file, keep **Source Start equal to Target Start** (the file already holds the timestamps you want, so shifting again would move the data a second time), confirm the **Time Column** and the **Field Matchup**, click **Preview**, then **Import**.

**What carries over, and what to check:**

- **Timestamps** are written to the file in UTC and read back as UTC, so a copy lands on exactly the same instants. TimescaleDB stores microsecond precision, so an InfluxDB timestamp finer than a microsecond is truncated.
- **Tags and device identity are not in the file.** Choose the TimescaleDB device, or fill in the InfluxDB Tags panel (including `device_identifier`), yourself on the import side.
- **Field names are matched one-to-one.** A column whose name is not a field in the destination gets no pre-filled field and starts with **Ignore** checked, so it is not written unless you un-check Ignore and pick a field for it. A TimescaleDB **wide** table cannot gain a column from this screen; import into the **narrow** table to keep every metric, which accepts any metric name. An InfluxDB destination offers **+ New field…** for a new field name.
- **Types can differ.** InfluxDB stores most numbers as floats, so decimals can arrive for a TimescaleDB wide column that is a whole-number type (`SMALLINT`, `INTEGER`, `BIGINT`). Such a value is skipped and listed in Preview and the result panel, or rounded if you tick **Round decimal values to whole numbers for integer columns**. Going the other way, a whole number bound for an existing InfluxDB float field is converted when **Allow float coercion** is ticked (the default).
- **Existing data at the same timestamps is overwritten.** Rows or points that match on timestamp (and device or tags) take the imported values.
- **Destination limits still apply.** An InfluxDB destination refuses a range older than its retention policy (Preview shows the error before anything is written), and a TimescaleDB import can take several minutes while compressed chunks in the range are decompressed.
- **Large ranges.** The export builds the whole range in memory before the download starts, so copy a very large range in pieces (for example a week at a time) rather than all at once.

### 4.7a Data Conversion — when a protocol map changes a unit scale

A protocol map can change the *scale* of a register. The EG4 `*_all` energy totals are the example: the map used to say `1kWh`
and now says `0.1kWh`, because the register really counts tenths of a kWh. The raw register value is unchanged, but the value MPG
publishes is now 10x smaller and has a decimal digit.

A wide-table column created under the old map is a `BIGINT` holding the old representation (`12345` for 1234.5 kWh). A new column
created under the new map is `DOUBLE PRECISION` holding `1234.5`. Mixing the two in one column would silently corrupt the series, so
MPG never changes such a column on its own.

**Which maps this applies to.** Only the maps shipped in this repository, and only for the changes the project has documented.
`protocols/scale_history.json` is the list of what MPG recognizes: each protocol, each metric, and its documented change
(`{"eg4_18kpv": {"epv1_all": {"from": 1.0, "to": 0.1}, ...}}`). Anything not on that list is **never detected, never nagged about
and never converted**:

- a **custom map** you wrote, or a shipped map you edited and saved under **another name**;
- any map that is not in the repository;
- a recognized map where **you** chose a different scale from the documented one.

Keeping the field structure of the map you use is your decision, and MPG does not second-guess it. Such a map behaves exactly as it
always has: no banner, no menu item, no notification, no conversion, and nothing is written to the database for it. To keep the old
structure of a shipped map, copy it to a new name and use the copy. A conversion will not run for a map MPG does not recognize.
Anything that is recognized still asks you first (see below).

Two things to know about that advice. The protocol name is part of the TimescaleDB table name (`device_metrics_wide__<name>`), so a copy
under a new name starts a **new wide table**: the history stays in the old one, and dashboards that read the wide table must be pointed
at the new one. And if you run Docker and have **added registers to one of the three maps this release changes** (`eg4_18kpv`, `eg4_v58`,
`lxp_12k_hybrid`), the update replaces that map in your volume. The start-up script saves your copy first, to
`config/backups/protocols/<date-time>/`, and warns in the container log. See
[Protocol maps and Docker updates](../../docker/protocol_maps_and_updates.md) for what to do next. If you put an old copy of such a
map back under the same name after the conversion, MPG changes nothing in the database, logs `MAP MISMATCH`, and keeps storing readings
at the converted scale until you update the map.

**Detection.** `metric_catalog.unit_mod` records the scale each column was created with. At startup the bridge compares it with the
scale the loaded map declares. For a recognized change, if the column holds the documented old scale, the map now declares the
documented new scale, and the column would have to be widened from an integer to a float type, MPG:

1. leaves the column and the catalog row exactly as they are and logs `SCALE CHANGE DETECTED ...` at WARNING level;
2. converts every new reading back to the stored scale before writing it (wide **and** narrow tables), so the series stays consistent,
   nothing is truncated and nothing is rejected;
3. records the pending conversion in a small `scale_conversion_state` table (so your answer survives restarts) and sends **one** push
   notification when MPG starts. It is not repeated on a timer and not repeated if the database reconnects; it is sent again only
   the next time MPG itself is started, while the conversion is still waiting.

**Asking you.** While the conversion is undecided every page of the web UI shows a warning banner and a modal, **Run data conversion
now?**, that cannot be dismissed until you choose. It explains what is happening, how long it should take (a rough estimate from your
database size), how much temporary disk space is needed, and what Yes and No do.

- **Yes** starts the conversion on a background thread inside MPG. A thermometer shows the live phase, percentage, elapsed time and
  ETA. It keeps running if you close the browser; a notification is sent when it finishes (or fails).
- **No** changes nothing except that **Timescale DB -> Data Conversion** appears in the menu so you can run it later. You will get the
  startup reminder each time MPG starts while it is still waiting, and no other nag.
- When a run finishes without errors nothing is pending any more, so the banner and the menu item disappear by themselves. If it fails,
  your data is unchanged and the menu item stays so you can retry.

**What the conversion does.** It runs in two stages.

*Stage 1, convert the data, is all or nothing.* For each affected protocol MPG pauses writes (readings are queued), pauses the
compression job, drops the wide rollup views, decompresses the chunks one at a time, then in **one transaction** retypes the columns to
`DOUBLE PRECISION` (dividing the stored values by the factor, using exact `numeric` arithmetic), rescales the matching rows in
`device_metrics_narrow` (only for devices of that protocol), and updates `metric_catalog` (`data_type`, `unit_mod`). If anything fails,
the transaction rolls back and nothing has changed. The moment it commits, your stored data is converted, compat mode is off, and
you get a notification saying so.

*Stage 2, bring the rollup views up to date.* It rebuilds the wide rollup views, then refreshes the four shared narrow rollup views
(hourly, daily, weekly, monthly) **one at a time**, each reported separately. On a large database, and especially on a hard drive, this
stage can take a long time. It cannot undo or fail the conversion: if it fails or is interrupted, your data is still correct, only the
rollups are stale until the next refresh, and **Timescale DB -> Rebuild Rollup Views** brings them up to date. Charts that read the
rollups show the old scale for history until they catch up; charts that read the raw tables are correct as soon as stage 1 commits.

**Locks.** Stage 1 needs locks that a long query on the same tables (a dashboard, a backup, a database tool scanning the table) can
hold. It never waits for them indefinitely, because a waiting schema change also queues every other query behind it. Each attempt waits
at most 30 seconds, then rolls back, pauses, and tries again, up to ten times. If the table stays busy it stops without changing
anything and the message names the sessions that were in the way. End or wait out that session and run it again; the chunks are
already decompressed, so the retry is quick to get back to this step.

**Reading the thermometer.** The bar is a position along the steps, not a clock. Only a step that counts its own work (decompressing
chunks) shows an ETA, and only for that step. A step that cannot report progress (the all-or-nothing transaction, and each rollup
refresh) shows moving stripes, how long that step has run, and a line from the database saying what it is doing: waiting for a lock
held by another session, waiting on disk I/O, or working. Sitting on one step for a long time is normal on a big database; a "waiting
for a lock" line is the one to act on. Compression of the decompressed chunks resumes through the normal compression policy; run
**Rebuild Compression** if you want it done at once.

Things to know:

- **Don't browse the big table while it runs.** Selecting `device_metrics_narrow` in a database tool such as pgAdmin, or opening its
  Statistics tab, starts a full scan of it. Each scan competes for the same disk, and several of them can slow the conversion badly.
- **A spinning disk is much slower than an SSD.** Expect hours, not minutes, for a database in the tens of gigabytes. One real 70 GB
  database (about 1.5 years of data) on a hard drive took 222 minutes end to end (about 3 hours 40 minutes), most of it in the data
  rewrite and the rollup refresh.
- **To see what the database is doing**, in `psql` or any SQL tool (read-only):
  `SELECT pid, state, wait_event_type, wait_event, now() - query_start AS running, left(query, 100) FROM pg_stat_activity WHERE datname = current_database() AND state <> 'idle';`
  A `wait_event_type` of `Lock` means it is blocked by another session; `IO` means it is waiting on the disk.
- **Take a backup first.** The data change is atomic, but decompression and the rollup rebuild are not part of that transaction.
- Free disk space for the decompressed data is needed while it runs (the dialog shows an estimate).
- Grafana panels that divide these fields by 10 themselves must be changed back to plain values afterwards.
- `catalog.unit_mod` is both the detector and the marker, so the conversion can never be applied twice.
- Changing `variable_mask` so a protocol crosses the 160-metric boundary (wide <-> narrow-only) in the same release as a scale change is
  not handled; convert first, then change the mask.

**Narrow-only protocols (more than 160 metrics).** An unmasked EG4 18kpv map has 374 variables, so it is stored only in the shared
`device_metrics_narrow` table. That history has exactly the same old-scale problem, but there is no wide table and no
`metric_catalog` row to remember the scale. For these protocols MPG keeps a small `narrow_scale_registry (protocol_name, metric_name,
unit_mod)` table, written the first time it sees a recognized protocol (an unrecognized one is never recorded), and everything above
works the same way with these differences:

- Detection compares the map's scale with that registry (`unit_mod` there is the marker, just as in the catalog for wide tables).
- New readings are converted back to the old scale as exact floats (no rounding).
- The conversion only rescales the protocol's rows in the narrow table (scoped to that protocol's devices) and updates the registry in
  the same transaction. No column type changes, no wide rollups; the shared narrow rollup views are refreshed afterwards.
- **Installs that predate the registry.** A recognized metric MPG has never recorded is baselined at the scale the map declares *now*,
  which is right for a new install and for an upgrade done *before* the map changed. If the map and the code change in the same
  upgrade, MPG uses the documented change in `protocols/scale_history.json`: when there is no record, the narrow table already holds
  rows for the metric, and the map declares the documented new scale, the stored history is taken to be at the documented old scale.
  It has no effect while the map still declares the old scale. The file currently covers the `*_all` energy totals of `eg4_18kpv`,
  `eg4_v58` and `lxp_12k_hybrid`. When a shipped map's unit scale changes in a future release, add its `from`/`to` entry to the file;
  that entry is what makes MPG recognize the change.

### 4.8 How the Three Ways of Changing Data Compare

| | Live ingestion | Metrics Edit (4.5) | Timeshift Data import (4.7) |
| --- | --- | --- | --- |
| **Where data comes from** | Scraper, via the bridge's flush queue | Existing rows in the selected table | An uploaded CSV or EG4 spreadsheet |
| **Tables written** | Narrow, plus wide when the protocol has one | The table you select; for a wide table, also the narrow table unless you untick *Also apply to the shared narrow table* | Narrow; a wide-table import also writes the wide table |
| **Existing rows** | Narrow: a duplicate is skipped. Wide: plain insert | Updated or deleted | Overwritten if the timestamp already exists |
| **Staged until Commit All Changes** | No | Yes | No — writes on confirm |
| **Flush worker paused** | No | Yes, for the duration | No |
| **Compression** | Background policy | Job paused, chunks in range decompressed | Job paused, chunks in range decompressed (same as Metrics Edit, but the flush worker keeps running) |
| **Rollup views** | Background refresh | Refreshed automatically over the edited range, for each stack edited (wide and narrow when the companion is used) | Not refreshed; refresh or rebuild afterward |
| **If TimescaleDB is down** | Queued to the persistent backlog (when `enable_persistent_storage` is on) and replayed later | Fails; the edit stays staged | Fails immediately; nothing is kept |

### 4.9 Bridge Diagnostic Panels

The TimescaleDB bridge's device page shows five read-only panels. Open it from the **Bridges** menu and choose the TimescaleDB bridge. (They are not in the **Timescale DB** menu, which holds the tools that change data: Metrics Edit, Timeshift Data, Delete Columns, Rebuild Rollup Views and Rebuild Compression.) The panels only observe. Nothing on them is clickable, and nothing they do creates, drops or changes anything.

Each panel loads separately, so a slow query in one cannot hold up the others. Until the bridge has connected to the database, a panel shows a "Still connecting to TimescaleDB" message instead of data. The page works with the first TimescaleDB bridge attached to the gateway. If a single table's query fails, only that row shows *Query failed*; the rest of the panel still renders.

#### Bridge Health

| Field | Meaning |
| --- | --- |
| **Rollup migration** | *In progress* while a rollup rebuild or Delete Columns is running. The flush worker is paused during this time and readings queue in memory. *Idle* when nothing is running. *Not initialized* before the rollup manager exists. |
| **Startup rollup refresh** | *Running in background* while the startup full refresh is in progress (rollup views may lag; avoid Rebuild until it finishes). *Idle* when nothing is running. *Not initialized* before the rollup manager exists. |
| **Backlog buffer** | Points currently held in the backlog against `max_backlog_size`, for example `120 / 10000 pts`. *(buffering)* appears when the count is above zero, meaning the database has been unreachable and data is waiting to be replayed. |
| **Auto-refresh Rollups** | `Every N h` (from `auto_refresh_interval`) or *Disabled*. |
| **Rollup setup** | How many rollup-enabled protocols have finished setting up their rollup views, for example `2 / 2 protocol(s)`. A lower first number means a protocol's rollup setup has not finished, for example after a failed Delete Columns rebuild. The bridge retries it after its next reconnect. |

A **Versions** group at the bottom of the panel shows what the database is running:

| Row | Meaning |
| --- | --- |
| **TimescaleDB** and **TimescaleDB Toolkit** | The extension version installed in this database, followed by *Up to date* (green) when it matches the version the server provides, or *Update available: x.y.z* (amber) when the server provides a newer one, which is normal after a Docker image upgrade. Hover over the amber text for the fix: set `auto_update_extensions = true`, or run `ALTER EXTENSION ... UPDATE`. If `auto_update_extensions` is already on, the tooltip says MPG will update it on the next start. |
| **PostgreSQL** | The server version. Information only, with no up-to-date check. |

*Up to date* means "matches what the server offers". MPG makes no outside network calls, so it cannot tell you whether a newer TimescaleDB has been released. To get one, pull a newer `timescaledb-ha` image (see *Upgrading TimescaleDB* in section 6.1). The versions are read from the database each time the panel loads, so after a manual `ALTER EXTENSION ... UPDATE` the panel is correct on the next refresh without restarting MPG. If the versions cannot be read, the group shows *Extension versions unavailable*.

Connection status is not repeated here. It is shown in the status badge at the top right of the page.

#### Storage Overview

One row for the shared narrow table (`shared_narrow`) followed by one row per wide table.

| Column | Meaning |
| --- | --- |
| **Table** | Protocol name, with the table name underneath |
| **~Rows** | An estimate taken from TimescaleDB's chunk statistics, not an exact count, hence the `~`. It can lag behind for newly created chunks. |
| **Size** | Total size of the hypertable, including its indexes, across all chunks |
| **Chunks** | Number of chunks |
| **Time Range** | Oldest and newest `m_time` in the table |

The panel covers the raw source tables only, not the rollup views. Use the chunk counts and sizes to judge whether the chunk intervals shown in the Compression & Retention panel suit your hardware.

#### Indexes

Lists every index on the narrow table, on every wide table, and on the lookup tables `protocol_registry`, `metric_catalog` and `device_info`. Rollup views are not included.

| Column | Meaning |
| --- | --- |
| **Index / Keys** | Index name with its key columns underneath. An index built on an expression shows *expression* instead; hover over the name to see the full definition. |
| **Table** | The table the index belongs to |
| **Type** | *Primary*, *Unique* or *Index* |
| **Size** | Index size. For a hypertable this is summed across all chunks. |
| **Scans** | How many times the query planner has used the index since the database statistics were last reset. It counts every reader, including Grafana. It is a running total, not a rate. |

A low or zero scan count means only that no query has chosen the index yet. *n/a* means the scan statistics could not be collected for that table; the names, sizes and keys are still correct.

#### Compression & Retention Status

Everything here is configuration or a calculation made when you open the panel. It does not query a policy's live state. The intervals shown are the ones the **next** connect, reconnect or Rebuild pass would apply, so a table whose existing chunks were created earlier may not match them yet.

The summary lists:

- **Compression:** Enabled or Disabled (`enable_compression`)
- **Raw table sizing:** *Dynamic (load-based)* or *Static (manual)* (`enable_dynamic_chunk_sizing`)
- **Raw data retention (drop_after):** the retention period for raw data and rollup views
- **Segment by (narrow) / (wide):** the compression segmenting columns

Below the summary are two tables. **Raw tables** has one row per raw table, and **Rollup views** has one group per protocol with a row per granularity. Both show:

| Column | Meaning |
| --- | --- |
| **Load** | For raw tables, writes per day modelled from the metric count and scrape interval. For rollup views, modelled rows per day. A dash means there is no live data yet. |
| **Band** | *Group 1 (light)* to *Group 5 (heavy)*, or a *Static* label: *Static (manual)* when dynamic sizing is off, *Static (no live data yet)* before any scraper has written, *Static (unparseable baseline)* if a default interval could not be read |
| **Compress After** | How old a chunk must be before it is compressed |
| **Chunk Time** | The chunk interval |

The band tables that these values come from are in *Hypertables, Compression and Retention* above. The band settings themselves are set in the code and cannot be changed from the panel.

#### Background Job Status

Lists TimescaleDB's own background jobs for every hypertable and rollup view the bridge manages: compression, retention and continuous-aggregate refresh policies. They are run by TimescaleDB's scheduler, not by MPG.

| Column | Meaning |
| --- | --- |
| **Job** | The job's procedure name (for example `policy_compression`, which is the name TimescaleDB gives a columnstore policy's job) with its job number underneath |
| **Target** | The table or view the job acts on |
| **Last Run** | *Success*, the failure status, or *Never run*, with the time of the last successful finish underneath |
| **Next Run** | When the scheduler will run it next |
| **Failures** | Total failed runs. Shown in red when above zero. |

A row is tinted red when its last run did not succeed. Repeated failures on a raw table's `policy_compression` job usually mean compression is colliding with live writes; widen that table's compress-after interval. A failing job is fixed with TimescaleDB's own job management, not from this panel. If no jobs are listed, the tables and views have no policies yet.

---

## 5. Example SQL Queries

### 5.1 Power Over Time

```sql
SELECT
  time_bucket('1 minute', m_time) AS t,
  avg(metric_value) AS power
FROM public.device_metrics_narrow
WHERE metric_name = 'pload'
GROUP BY t
ORDER BY t;
```

### 5.2 Daily Energy Estimate

```sql
SELECT
  date_trunc('day', m_time) AS day,
  sum(metric_value) * 1/60 AS kwh
FROM public.device_metrics_narrow
WHERE metric_name = 'pload'
GROUP BY day
ORDER BY day;
```

### 5.3 Device Health (Last Seen)

```sql
SELECT
  device_info_id,
  max(m_time) AS last_seen
FROM device_metrics_narrow
GROUP BY device_info_id;
```

### 5.4 All metrics from public.device_metrics_wide

```sql
SELECT * FROM public.device_metrics_wide__eg4_18kpv
ORDER BY m_time ASC, device_info_id ASC 
```

---

## 6. Docker Compose Installation

### 6.1 Images Used in the stack

- **TimescaleDB HA:** `timescaledb-ha:pg18`  The Timescale DB Application
     Note that currently this image is approximately 4.5 gb in size.
- **Protocol Gateway:** `buxtoncalvin/multiprotocolgateway:latest` The MPG application/inverter scraper
- **Grafana:** `grafana/grafana:latest`   The graphing application
- **PostGres Admin:** `dpage/pgadmin4:latest` The database administration application

#### Requirements

- **TimescaleDB 2.18.0 or newer** (the current release is recommended). Current `timescaledb-ha` images meet this. See the version note under *Startup* in *How Data Flows Through MPG*.
- **Python 3.11 or newer** for MPG when it is installed directly rather than run in Docker. The Docker image already includes a suitable Python.

#### Upgrading TimescaleDB

Pulling a newer `timescaledb-ha` image updates the server software, but each database keeps the extension version it was created with until the extension is updated. MPG logs a warning at startup when the two differ.

**Let MPG do it (recommended for most users).** Set this in the TimescaleDB section of `config.cfg`, or tick it on the bridge's settings page, and restart MPG:

```ini
auto_update_extensions = true
```

At startup MPG then runs `ALTER EXTENSION ... UPDATE` for `timescaledb` and then `timescaledb_toolkit`, and logs each step. It does this before anything else connects, in your database, in `postgres` and in `template1`, and again whenever it reconnects after an outage (see *Upgrading the database: how MPG handles it* above). It is **on by default**. Things to know before relying on it:

- **It is one-way.** An extension cannot be downgraded. Take a backup first.
- **It needs a database user that owns the extension, normally a superuser.** The default user in the Docker setup is one. If yours is not, MPG logs the reason together with the manual command, and carries on with the older version.
- **Other programs connected to the same database are disconnected** at the moment an update actually happens (for example Grafana or pgAdmin). They reconnect on their own, and you may see one failed query.

It is safe to leave switched on: MPG still runs the check at startup, but once the versions match it changes nothing. Switch it off (`auto_update_extensions = false`) only if you want to control add-on updates yourself.

**Or do it by hand.** Connect to the target database (for example `solar`) with `psql` and run, as the **first command** of a new session:

```sql
ALTER EXTENSION timescaledb UPDATE;
ALTER EXTENSION timescaledb_toolkit UPDATE;
```

Restart MPG afterwards. `ALTER EXTENSION ... UPDATE` must be the first statement in the session; a tool that runs other commands on connect (some pgAdmin setups) can make it fail.

#### Startup log messages

| Log message | Meaning and fix |
| --- | --- |
| *TimescaleDB x.y.z is too old: this module requires 2.18.0 or newer* | Upgrade the server image, then set `auto_update_extensions = true` or run `ALTER EXTENSION timescaledb UPDATE;` as above. The bridge does not start until you do. |
| *Extension 'timescaledb' is at x in database ... but the server provides y* | Warning only. Set `auto_update_extensions = true`, or run the `ALTER EXTENSION ... UPDATE` commands above, to use the newer version. |
| *auto_update_extensions: updating 'timescaledb' x -> y* | MPG is updating the extension now. Other connections to the database are dropped and reconnect. |
| *auto_update_extensions: could not update ...* | The database user is not allowed to update the extension. The message includes the reason and the manual command to run as a superuser. MPG continues with the older version. |
| *preflight: 'timescaledb' in 'solar' is current* | MPG checked the add-ons before connecting and they are up to date (or were just updated). Normal. |
| *preflight: ... server not answering; not waiting any longer* | The database did not answer within about 30 seconds. MPG starts anyway and keeps trying in the background; readings are saved to the backlog file meanwhile. |
| *preflight: could not update 'timescaledb' ...* | The database user may not update add-ons. The message includes the manual command to run as a superuser. |
| *Initial connect failed* / *database unreachable and this device has no id yet* | MPG started while the database was unavailable. Readings are being saved to the backlog file and are sent when the database is back. See *Starting when the database is not ready*. |
| *could not access file "timescaledb-x.y.z": No such file or directory* | The database still asks for an old add-on version that the new image no longer contains. With `auto_update_extensions = true` MPG repairs this itself; otherwise run `ALTER EXTENSION timescaledb UPDATE;` as above. |
| *Could not create the 'timescaledb' (or 'timescaledb_toolkit') extension* | The server lacks TimescaleDB, or the database user may not create extensions. Use a TimescaleDB image, or create the extension once as a superuser. |
| *Not enabling columnstore on `<table>`: ...* | A segment-by or order-by setting is invalid for that table. The table is left unchanged; the message names the problem column. |
| *Invalid `<setting>` interval ...* | A chunk, compress-after, retention or rollup interval is not a plain interval such as `1 day`. The existing policy is left unchanged. |

### 6.2 Example docker-compose.yml

```yaml
version: "3.9"

services:

  18kPV_timescaledb:
    container_name: 18kPV_timescaledb
    image: buxtoncalvin/multiprotocolgateway:latest
    restart: always
    security_opt:
      - apparmor:unconfined
    environment:
      - TZ=America/Los_Angeles
    volumes:
      - /home/multiprotocolgateway4/config:/app/config
      - /home/multiprotocolgateway4/protocols:/app/protocols
      - /home/multiprotocolgateway4/backlogs:/app/backlogs
      - /home/multiprotocolgateway4/logs:/logs
    ports:
      - "1717:1717"
    expose:
      - "1717"
    depends_on:
      - timescaledb
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"

  timescaledb:
    image: timescale/timescaledb-ha:pg18
    environment:
      POSTGRES_PASSWORD: your-password
      POSTGRES_USER: your-user-name
      # the database name; must match the `database` setting in the MPG config
      POSTGRES_DB: solar
    ports:
      # we change the access port here to allow for other postgres dbs
      - "5431:5432"
    volumes:
      # note the ha version of timescaledb uses a different data storage path compared to the standard postgres database
      # so the volume is mapped in the environment variable to account for any future changes to the path-- which as of 3/3/2026 doesn't work. So direct mapping to timescaledb-ha data folder: /home/postgres/pgdata
      #- /home/timescaledb:/var/lib/postgresql/data
      # current data path in timescale.
      - /home/timescaledb:/home/postgres/pgdata

  grafana:
    container_name: grafana
    image: grafana/grafana:latest
    restart: always
    security_opt:
      - apparmor:unconfined
    ports:
      - 3000:3000
    env_file:
      - '/home/grafana/env.grafana'
    environment:
      - GF_AUTH_ANONYMOUS_ENABLED=true
      - GF_SECURITY_ALLOW_EMBEDDING=true
      - GF_DATABASE_USER=your-user-name
      - GF_DATABASE_PASSWORD=your-password
    user: '1000'
    depends_on:
      - timescaledb
    volumes:
      - /home/grafana:/var/lib/grafana

  postgres_admin:
    image: dpage/pgadmin4:latest
    container_name: pgadmin
    restart: always
    security_opt:
      - apparmor:unconfined
    environment:
      PGADMIN_DEFAULT_EMAIL: Blah@Gmail.Com
      PGADMIN_DEFAULT_USER: your-user-name
      PGADMIN_DEFAULT_PASSWORD: your-password
      PGADMIN_DISABLE_POSTFIX: true
    volumes:
      - /home/pgadmin:/var/lib/pgadmin
    ports:
      #  set the port to 8181 to avoid typical port 80 conflicts
      - "8181:80"
    depends_on:
      - timescaledb

```

---

## General configuration

### 6.3 Grafana Setup

```text

- Open Grafana: <http://localhost:3000>
- Login: admin / admin   or your username/password
- Add data source:
- Type: PostgreSQL
- Host: timescaledb:5432   (inside the compose network the database listens on 5432;
                            5431 is only the port published on the host, so use
                            <host-ip>:5431 if Grafana runs outside this compose stack)
- Database: solar   (the POSTGRES_DB / `database` value)
- User: your-TSDB user-name
- Password: your-TSDB-password
- SSL: disabled
- Enable TimescaleDB option
- Create panels using SQL queries

```

### 6.4 MPG Configuration File Simple General (config.cfg)

```ini
[general]
read_mode = sequential

[logging]
log_dir = logs
log_file = gateway.log
level = INFO
# weekly | daily | size
rotation = weekly
# Monday rollover
when = W0
interval = 1
# keep 4 weeks
backup_count = 4
# 100MB (only if size-based)
max_bytes = 104857600
console = true

# Notification channels used by the TimescaleDB bridge for connection lost/restored
# and stale data alerts. Leave a channel disabled if you don't use it.
[messages]
enabled = true
default_title = MPG Notification
pushover_enabled = true
pushover_api_token = your_token_here
pushover_user_key = your_user_key_here
telegram_enabled = false
telegram_bot_token = your_bot_token_here
telegram_chat_ids = your_chat_id_here

# can be any name in the format transport.<n>
# changing the name will result in a new device being created in the Timescale DB.
[transport.Inverter]
log_level = DEBUG
transport = modbus_tcp
protocol_version = eg4_18kpv
host = 10.17.2.65
port = 502
bridge = transport.timescaledb
read_interval = 15

# Device descriptions used by Timescale for scraping an inverter/device.
manufacturer = EG4
model = 18KPV
serial_number = 4066670074
location = home
name = EG4 18kpv1
# If you want to retrieve the serial number from the inverter, uncomment the below Serial_Number and comment the above.
# You must include Serial_Number in the list in the variable_mask file along with any other variables you want to capture.
# or leave the variable_mask file blank to capture all variables.

# Serial_Number =

[transport.timescaledb]
log_level = DEBUG
transport = timescaledb
host = 10.17.2.42
port = 5431
database = solar1
username =  your-username
password = your-password

### All of the below are optional and are set to defaults if not specified
# force float coerces all values obtained to be of the float type.
force_float = true

# persistent backlog settings
enable_persistent_storage = true
backlog_storage_path = backlogs
backlog_file_name = no_connect_timescale_backlog

# max data points to store in backlog (oldest are evicted first)
max_backlog_size = 10000
# seconds-->  equal to 24 hours (applied when the backlog is loaded at startup)
max_backlog_age = 86400

# TSDB Connection monitoring settings
# number of tries per reconnect cycle (0 = unlimited)
reconnect_attempts = 5
# seconds
reconnect_delay = 5

# Exponential backoff settings (reconnect delay doubles on each failure)
use_exponential_backoff = true
# seconds --> 5 minutes
max_reconnect_delay = 300

## hypertable and rollup options
# changing rollup settings after data has been written, will result in automatic view deletions and rebuilds
migrate_data = True
# Update the TimescaleDB / Toolkit extensions at startup when the server provides newer versions (back up first; needs a superuser user)
auto_update_extensions = True
enable_compression = True
enable_dynamic_chunk_sizing = True
enable_rollups = True
# Seconds between rollup refreshes (6 hours)
auto_refresh_interval = 21600
enable_auto_refresh = True
# Seconds a refresh session may block other refreshes before it is cancelled (1 hour; 0 = never cancel)
stuck_refresh_cancel_after = 3600
# Always fully refresh every rollup at startup, in the background (False: only newly created or rebuilt rollups)
full_refresh_on_startup = False
drop_after = 1 year

# stale data settings
# seconds every value must stay unchanged before the data is stale (300 = 5 minutes)
stale_data_timeout = 300
# reconnect requests to the scraper per stale period (0 = never request a reconnect)
max_stale_attempts = 3
# minutes between those reconnect requests
retry_delay_mins = 5

# tells MPG to wait until all metrics have been read to write data to timescaledb
write_requires_complete_cycle = True
```

Notification settings (Pushover and Telegram) are set once in the `[messages]` section, not in the TimescaleDB section. The connection pool is sized automatically, so there are no pool settings to configure.

### 6.5 UTC Timestamp Toggle Feature

#### Timestamp Overview

This feature allows you to configure the TimescaleDB transport to use UTC timestamps instead of the local machine timezone for all time-series data. This is particularly useful for:

- Multi-site deployments across different timezones
- Consistency in timestamp comparison and aggregation
- Simplified rollup boundary calculations
- Easier data interpretation and querying

#### Configuration

##### Setting the UTC Timestamp Mode

Add the following option to your TimescaleDB transport configuration in `config.cfg`:

```ini
[timescaledb_section_name]
host = localhost
port = 5432
database = solar
username = postgres
password = your_password

# Enable UTC timestamps (default: False)
use_utc_timestamp = True
```

##### Default Behavior

- **Default Value**: `False` (uses local machine timezone)
- **Backward Compatible**: Existing deployments continue to use local timezone unless explicitly configured
- **Process-wide**: The setting is read from the TimescaleDB bridge's section, but it switches a single global timestamp mode for the whole MPG process

#### How It Works

##### Timestamp Generation

When `use_utc_timestamp = True`:

- All new timestamps are generated in UTC timezone using `datetime.now(timezone.utc)`
- All database timestamp fields use UTC-aware datetime objects

When `use_utc_timestamp = False` (default):

- Timestamps use the local machine timezone via `datetime.now().astimezone()`
- Behavior matches the original implementation

##### Affected Components

###### Database Tables

The following timestamp columns are affected:

- **ProtocolRegistry**: `created_at`, `updated_at`, `last_refresh_at`
- **MetricCatalog**: `created_at`
- **DeviceInfo**: `created_at`, `updated_at`
- **DeviceMetricsNarrow**: `m_time` (primary key - time-series data)
- **DeviceMetricsWide**: `m_time` (time-series data)

###### Rollup Calculations

- The rollup refresh policies are anchored at `anchor_start_time_utc` (`2000-01-01 00:00:00+00`), a fixed UTC instant
- Buckets are built with `time_bucket(interval, m_time, '<timezone>')`, where `<timezone>` is `UTC` in UTC mode and the machine's local timezone otherwise. Day, week and month buckets therefore start at UTC midnight in UTC mode and at local midnight in local mode
- Hourly, daily and weekly views are stacked (each built from the one before it). The monthly view is built directly from the raw table

###### Stale Data Detection

- Timestamp comparisons in stale data detection continue to work correctly
- The elapsed time calculation uses the same timezone consistently

#### Implementation Details

##### Initialization Flow

1. Configuration is read from `config.cfg`
2. `use_utc_timestamp` setting is loaded in `TimescaleDB.__init__()`
3. `configure_application_timezone` is called to set the global flag
4. All subsequent timestamp generations of _now_tz use the configured timezone

#### Boundary Conditions and Rollup Alignment

##### Time Bucket Boundaries

TimescaleDB's `time_bucket()` function works with timezone-aware timestamps. The system:

- Passes the bridge's timezone (`UTC` or the local zone) to `time_bucket()`, so bucket boundaries follow that timezone
- Anchors each view's refresh policy at `anchor_start_time_utc = "2000-01-01 00:00:00+00"`
- Builds daily from hourly and weekly from daily; monthly is built from the raw table

##### Example Rollup Bucket Sizes

```ini
- Hourly Rollup: 1 hour bucket, refresh-policy start offset 3 hours
- Daily Rollup: 1 day bucket, refresh-policy start offset 3 days
- Weekly Rollup: 1 week bucket, refresh-policy start offset 3 weeks
- Monthly Rollup: 1 month bucket, refresh-policy start offset 3 months
```

The bucket sizes are the same in either mode; only where the boundaries fall changes.

##### Data Consistency

- **No Mixed Timezones**: All timestamps in a transport instance use the same timezone
- **Timezone-Aware**: All datetime objects include timezone information
- **No Conversion Loss**: UTC timestamps have full precision without DST ambiguity

#### Migration Considerations

##### Switching from Local to UTC

⚠️ **Important**: Switching the `use_utc_timestamp` setting after data has been collected will result in:

- Existing data retains its original timezone
- New data uses the new timezone setting
- A temporal discontinuity at the transition point

**Recommendation**:

- Set the timezone mode before data collection begins, or
- Create a new database/transport instance if changing timezones mid-operation

##### Data Continuity

If you must transition:

1. Document the switch time
2. Consider data export/reimport with timezone conversion
3. Set up separate rollup views if needed to handle the transition period

#### Usage Examples

##### Configuration Example 1: UTC for Cloud Deployment

```ini
[timescaledb]
host = cloud-tsdb.example.com
port = 5432
database = solar
username = cloud_user
password = ${TSDB_PASSWORD}
use_utc_timestamp = True
enable_rollups = True
auto_refresh_interval = 21600
```

##### Configuration Example 2: Local Timezone (Default)

```ini
[timescaledb]
host = localhost
port = 5432
database = solar
username = postgres
password = postgres
use_utc_timestamp = False  # Default, can be omitted
```

##### Programmatic Configuration

```python
from configparser import ConfigParser
from MultiProtocolGateway.classes.transports.timescaledb import TimescaleDB

config = ConfigParser()
config.read('config.cfg')

# Enable UTC timestamps
config['timescaledb']['use_utc_timestamp'] = 'True'

# Initialize transport
tsdb_transport = TimescaleDB(config['timescaledb'])
# Timestamps will now use UTC
```

#### Query Examples

##### Querying Data with Different Timezones

```sql
-- When using UTC timestamps, all comparisons are in UTC
-- Query data from the last 24 UTC hours
SELECT * FROM device_metrics_narrow
WHERE m_time >= NOW() - INTERVAL '1 day'
ORDER BY m_time DESC;

-- Time zone conversion on query (if needed for display)
SELECT 
    m_time AT TIME ZONE 'US/Eastern' as local_time,
    metric_name,
    metric_value
FROM device_metrics_narrow
WHERE m_time >= NOW() - INTERVAL '1 day'
ORDER BY m_time DESC;
```

##### Verifying Timestamp Timezone

```sql
-- Check the timezone of timestamps
SELECT 
    m_time,
    timezone(m_time) as tz,
    m_time AT TIME ZONE 'UTC' as in_utc
FROM device_metrics_narrow
LIMIT 1;
```

#### Troubleshooting

##### Issue: Timestamps Still in Local Timezone

**Cause**: Configuration not reloaded or transport not restarted
**Solution**: Restart the transport service after changing the configuration

##### Issue: Rollup Views Not Updating

**Cause**: Timezone boundary misalignment in legacy data
**Solution**: Verify `anchor_start_time_utc` setting and consider dropping/recreating views

##### Issue: Historical Data Shows Wrong Timezone

**Cause**: Settings changed mid-operation
**Solution**: This is expected behavior - see "Migration Considerations" section

#### Technical Notes

##### Why UTC for Rollups?

- **Consistency**: UTC eliminates DST (Daylight Saving Time) complications
- **Simplicity**: Hour boundaries are always at UTC hour marks
- **Correctness**: No ambiguous times during DST transitions
- **Interoperability**: Works seamlessly across timezones

##### DateTime Behavior

- **`datetime.now(timezone.utc)`**: Returns current time in UTC with UTC tzinfo
- **`datetime.now().astimezone()`**: Returns current time in local timezone with local tzinfo
- **`datetime.now()`**: Returns naive datetime (no timezone info) - NOT USED

All timestamps generated by this system are timezone-aware to prevent ambiguity.

#### References

- [Python datetime.timezone documentation](https://docs.python.org/3/library/datetime.html#datetime.timezone)
- [TimescaleDB time_bucket function](https://docs.timescaledb.com/latest/api/#time_bucket)
- [TimescaleDB continuous aggregates](https://docs.timescaledb.com/latest/overview/continuous-aggregates/)

---

## Summary

The TimescaleDB module provides a production-grade ingestion and monitoring layer that integrates cleanly with the Multi Protocol Gateway. It is designed to be predictable, observable, and resilient — pairing naturally with inverter telemetry, industrial sensors, and edge data collection workloads.

The TimescaleDB module provides:

- Reliable time-series persistence into narrow and wide hypertables
- Stale data detection that skips frozen readings and asks the gateway to reconnect the scraper, with configurable limits
- Self-healing database reconnect with a disk backlog that is replayed on recovery
- Automatic compression, retention and hourly / daily / weekly / monthly rollup views
- Read-only diagnostic panels for bridge health, storage, indexes, compression and retention, and background jobs
- Support for Grafana visualization
- Admin tools for correcting historical data (Metrics Edit) and for exporting, time-shifting and re-importing it (Timeshift Data), without needing direct database access
