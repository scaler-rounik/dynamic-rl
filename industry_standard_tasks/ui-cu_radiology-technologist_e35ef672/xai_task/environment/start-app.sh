#!/bin/bash
# Pre-rollout hook (run with sudo): start the mrl-radiology-technologist-cu app suite inside this sandbox, point the "app" hostname at
# it and wait for the app's compose health check. xAI sandboxes drop the image's /var/run -> /run symlink and start
# with an empty /run; an empty /swapfile stops start scripts from writing a swap file.
set -uo pipefail
[ -e /var/run ] || ln -s /run /var/run
[ -e /var/lock ] || [ -L /var/lock ] || ln -s /run/lock /var/lock
mkdir -p /run/lock /run/php /run/sshd
grep -qE '^127\.0\.0\.1[[:space:]]+app$' /etc/hosts || echo '127.0.0.1 app' >> /etc/hosts
[ -e /swapfile ] || touch /swapfile
if [ ! -e /run/task-app.started ]; then
  touch /run/task-app.started
  setsid nohup nice -n 5 /opt/task/app-cmd.sh >/var/log/app-start.log 2>&1 </dev/null &
fi
n=0
while [ $SECONDS -lt 900 ]; do
  n=$((n+1))
  timeout 60 sh /opt/task/app-health.sh >/dev/null 2>&1 && { echo "app healthy after ${SECONDS}s"; exit 0; }
  [ $((n % 6)) = 0 ] && echo "waiting for app (${SECONDS}s)"
  sleep 5
done
echo "app did not become healthy after ${SECONDS}s" >&2
tail -50 /var/log/app-start.log >&2
exit 1
