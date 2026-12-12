#!/bin/bash
# Description: Config folder logic (Preservation Mode) --- Create sub-folders and seed them, but don't touch user files.
# File: entrypoint.sh
# Config folder logic (Preservation Mode) ---
# Create sub-folders and seed them, but don't touch user files.
CONFIG_SUBS=("backups" "data-db" "examples")

mkdir -p /app/config

for sub in "${CONFIG_SUBS[@]}"; do
    dest="/app/config/$sub"
    # Create the sub-folder if the user doesn't have it
    mkdir -p "$dest"
    
    # If the sub-folder is empty, seed it from defaults
    if [ -z "$(ls -A "$dest" 2>/dev/null)" ]; then
        echo "Seeding empty config sub-folder: $sub"
        cp -R /defaults/config/"$sub"/. "$dest/"
    fi
done

# If the user doesn't have a config file at all, seed it from the examples folder
if [ ! -f "/app/config/config.cfg" ] && [ -f "/defaults/config/examples/config.cfg" ]; then
    echo "First run detected: Seeding default config.cfg from examples..."
    cp "/defaults/config/examples/config.cfg" "/app/config/config.cfg"
fi

# Copy any other top-level files if they exist in the root defaults folder
cp -n /defaults/config/*.cfg /app/config/ 2>/dev/null
cp -n /defaults/config/*.csv /app/config/ 2>/dev/null
cp -n /defaults/config/*.txt /app/config/ 2>/dev/null

# Protocols folder logic (Fresh/Sync Mode) ---
# Ensure the mounted folder matches the latest protocols in the image.
echo "Refreshing protocols from image..."
mkdir -p /app/protocols

# Same rule as `cp -ru` (only copies if the image file is newer, leaving unique local files untouched), except that a map the image
# is about to replace is saved first to /app/config/backups/protocols/<timestamp>/ and listed in the log, so a user's edited map
# (for example registers added with the analysis function) is never lost.  See tools/sync_protocols.sh.
if [ -f /app/tools/sync_protocols.sh ]; then
    bash /app/tools/sync_protocols.sh /defaults/protocols /app/protocols /app/config/backups/protocols || {
        echo "Protocol sync script failed; falling back to a plain update."
        cp -ru /defaults/protocols/. /app/protocols/
    }
else
    cp -ru /defaults/protocols/. /app/protocols/
fi

# Start the App ---
exec "$@"