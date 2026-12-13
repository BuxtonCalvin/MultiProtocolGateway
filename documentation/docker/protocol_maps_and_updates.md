# Protocol maps and Docker updates

The register maps live in the `protocols` volume, so you can edit them (for example, by adding registers with the analysis
function). An update ships new maps inside the image, and when the container starts it refreshes the volume from the image. This page
explains what that does to a map you have edited, and how to keep your changes.

## What the update replaces

The container copies a shipped map into the volume when the image's copy is **newer** than the one in the volume (the same rule as
`cp -u`). Two consequences:

* A map the project did **not** change in this release is left alone, even if you edited it.
* A map the project **did** change after you edited yours is replaced, and your edit is gone from the volume.

Files that exist only in your volume (a map you wrote or copied to a new name) are never touched.

## What the update does now to protect your edits

Before the container replaces a map whose content differs from what the image last installed, it **saves your copy first**:

* The saved copy goes to `config/backups/protocols/<date-time>/`, in the same relative path as the map
  (for example `.../eg4/eg4_18kpv.input_registry_map.csv`), together with a `REPLACED.txt` listing every file in that set.
* The container log prints a `WARNING` block with the same list and the folder name.
* MPG tells you in the web UI and by notification (see the next section).
* The newest 10 backup sets are kept. Set `MPG_PROTOCOL_BACKUPS_KEEP` in the container's environment to keep a different number.
* The first start after this safeguard is added has no record of what was installed before, so it saves **every** different file it
  replaces, edited or not. After that, only files that really differ from what was installed are saved.

If the sync script is ever missing or fails, the container falls back to the plain update, so it always starts.

**Updating from an image older than this safeguard?** The new image's start-up script does the replacing, so your edited maps are
saved. Copying them somewhere yourself before you update costs nothing and is still a good habit.

## How MPG tells you

The update happens before MPG starts, so MPG picks the news up from a small file the sync script leaves behind
(`config/backups/protocols/PENDING_NOTICE.tsv`):

* **A banner on every page** of the web UI, until you dismiss it. It leads with the saved copies that contain **registers the new map
  does not have**. Those are almost certainly your additions, and the banner names them with a count. The first update after this
  safeguard was added saves every different file it replaces, edited or not, so the banner separates the two groups. "Show all files"
  lists each file with one of: *N registers not in the new map*, *no registers missing from the new map (probably an older shipped
  version)*, *differs from the new version (not compared)* (files that are not register-map CSVs), or *saved copy no longer
  available* (older backups are cleaned up).
* **One notification each time MPG starts** while the notice is still pending, sent through your configured messaging services. It is
  urgent when a saved copy has registers the new map lacks. It never repeats on a timer, and loading pages sends nothing.
* **Dismiss** removes the banner and stops the startup notification. It does not delete the saved copies, which stay in
  `config/backups/protocols/` until the newest-10 cleanup removes them.

The check compares registers by their register address and variable name, so a changed unit or description is not counted as an added
register. Outside Docker there is no sync script, so no banner or notification ever appears.

## After an update replaced a map you edited

1. Find your saved copy in `config/backups/protocols/<date-time>/`.
2. Re-apply your added registers to the **new** version of the map. Do not copy the old file back over it: you would lose the
   project's changes to that map. In this release the 14 `*_all` energy rows of `eg4_18kpv`, `eg4_v58` and `lxp_12k_hybrid` changed unit
   from `1kWh` to `0.1kWh`.

## Keeping a map unchanged across updates

Copy it to a new name and use the copy. A map with a name the project does not ship is never replaced, and the TimescaleDB unit
conversion never runs for it. One thing to know first: **the protocol name is part of the TimescaleDB table name**
(`device_metrics_wide__<name>`), so a copy under a new name starts a new wide table. Your existing wide-table history stays in the old
table, and dashboards that read the wide table need pointing at the new one.

## Restoring an old copy of a shipped map under the same name

If your TimescaleDB data has already been converted and you put an old copy of the map (with the `1kWh` units) back under the original
name, MPG notices. It changes nothing in the database, logs `MAP MISMATCH`, sends one notification, and stores new readings at the
converted scale so the history stays consistent. The map is still out of date, so update it to the current version.
