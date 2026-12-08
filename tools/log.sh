#!/bin/sh
# Append a timestamped line to a log file.   usage: log.sh LOGFILE MESSAGE...
f="$1"; shift
mkdir -p "$(dirname "$f")"
printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S %Z')" "$*" >> "$f"
