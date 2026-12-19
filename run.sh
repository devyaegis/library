#!/usr/bin/env bash
# Run Library from this folder without installing it.
cd "$(dirname "$0")" && exec python3 -m library "$@"
