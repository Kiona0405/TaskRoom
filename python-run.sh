#!/bin/sh
# exec keeps Codex as the parent PID for lifecycle hooks.
minor=9
if [ "$1" = --mac-build ]; then
    minor=11
    shift
fi
for interpreter in python3 python3.11 python3.12 python3.13 python3.14 python3.10 python3.9 \
    /opt/homebrew/bin/python3 /usr/local/bin/python3 \
    /opt/homebrew/bin/python3.1[1-9] /usr/local/bin/python3.1[1-9] python; do
    if command -v "$interpreter" >/dev/null 2>&1 &&
        "$interpreter" -c 'import sys; sys.exit(sys.version_info < (3, int(sys.argv[1])))' "$minor" 2>/dev/null; then
        exec "$interpreter" "$@"
    fi
done
echo "Task Room requires Python 3.$minor or later on PATH." >&2
exit 1
