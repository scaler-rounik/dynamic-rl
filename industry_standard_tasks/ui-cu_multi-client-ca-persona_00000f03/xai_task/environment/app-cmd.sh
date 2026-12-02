#!/bin/sh
# The app image's own entrypoint + command, with its environment and working directory.
set -a; . /opt/task/app.env; set +a
# /api/state needs HTTP Basic here (mrl_persona.STATE_AUTH): the key the app starts with, kept for capture.sh
if [ -z "${AUTH_KEYS:-}" ]; then
  AUTH_KEYS=$(python3 -c 'import base64, secrets; print(base64.b64encode(("runtime:" + secrets.token_urlsafe(32)).encode()).decode())')
  export AUTH_KEYS
fi
key=${HUB_AUTH_KEYS:-$AUTH_KEYS}; key=${key%%,*}
case $key in *:*) key=$(printf '%s' "$key" | base64 -w0) ;; esac
(umask 077; printf '%s' "$key" > /run/task-state-auth)
cd /app
exec /app/combined/start.sh
