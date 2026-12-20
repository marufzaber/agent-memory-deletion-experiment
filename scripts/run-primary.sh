#!/bin/bash
# Primary free-mode runs (default: E3 then E4), resumable, with a load guard. Operational only: no experiment code.
#
# Load guard: above a 1-minute load of 8 the harness container is throttled to 0.25 CPU (docker update), not frozen:
# a frozen (docker pause) harness lets the Neo4j client's read timer run out mid-call (IncompleteCommit "read timed
# out"), which crashed E3 three times on 2026-12-18. Below 4 it gets its normal cap back: 2 CPUs while load < 2,
# else 1. GUARD=pause restores the old freeze behaviour.
#
# Resume: a run that fails is resumed without limit, with backoff (1, 2, 4 ... up to 30 min). It stops only when 3
# attempts in a row make no progress (the finished-trial count does not grow), so one bad cell cannot loop forever.
# A run is done only when it exits 0 AND every trial of the design is finished (scripts/trial_status.py), so an exit 0
# without the work (e.g. the stack failed to start) is not "done".
#
# Takeover: if a harness container of this project is already running (an earlier runner's run), this runner waits
# for it to exit before it starts anything, and adopts a paused one (unpauses it under the guard's rules).
# Usage: scripts/run-primary.sh [e3|e4 ...]   (default: e3 e4); copy it under data/ before running, so later edits
# of the tracked file cannot change a running script.
cd "${MGE_DIR:-$(dirname "$0")/..}"
unset MGE_EXP_ANTHROPIC_KEY ANTHROPIC_API_KEY
export HARNESS_IMAGE=mge-e2e5:latest COMPOSE_PROFILES=e2e5
LOG=data/primary.log
GUARD=${GUARD:-throttle}
P=label=com.docker.compose.project=mge-e2e5
H=label=com.docker.compose.service=harness
log() { echo "$(date '+%F %T') $*" >> $LOG; }
harness_ids() { docker ps -q --filter $P --filter $H "$@"; }

guard() {   # runs alongside the experiment
  state=normal   # normal | low (throttled or paused)
  hp=$(harness_ids --filter status=paused)
  if [ -n "$hp" ]; then   # adopt an earlier runner's paused harness
    state=low
    if [ $GUARD = throttle ]; then   # a frozen client is the crash mode: convert to throttled at once
      docker update --cpus 0.25 $hp >/dev/null 2>&1; docker unpause $hp >/dev/null 2>&1
      log "GUARD adopts a paused harness: throttled to 0.25 CPU and unpaused"
    else log "GUARD adopts a paused harness (stays paused until load < 4)"; fi
  fi
  while sleep 20; do
    [ -f data/primary.done ] && return
    l=$(cut -d' ' -f1 /proc/loadavg)
    h=$(harness_ids); hp=$(harness_ids --filter status=paused)
    [ -z "$h$hp" ] && { state=normal; lasth=; continue; }
    [ -n "$h" ] && [ "$h" != "${lasth:-}" ] && { cap=1; lasth=$h; }   # a new run container starts at the compose cap
    if [ $state = normal ] && awk "BEGIN{exit !($l > 8)}"; then
      if [ $GUARD = pause ]; then docker pause $h >/dev/null 2>&1; log "PAUSE harness load=$l"
      else docker update --cpus 0.25 $h >/dev/null 2>&1; cap=0.25; log "THROTTLE harness 0.25 CPU load=$l"; fi
      state=low
    elif [ $state = low ] && awk "BEGIN{exit !($l < 4)}"; then
      [ -n "$hp" ] && docker unpause $hp >/dev/null 2>&1
      h=$(harness_ids); [ -n "$h" ] && docker update --cpus 1 $h >/dev/null 2>&1; cap=1
      state=normal; log "RESUME load=$l"
    elif [ $state = normal ] && [ -n "$h" ]; then
      # CPU cap: 2 CPUs while the host is quiet (load < 2), back to 1 above 4
      if awk "BEGIN{exit !($l < 2)}" && [ "${cap:-1}" != 2 ]; then docker update --cpus 2 $h >/dev/null && cap=2 && log "CAP 2 load=$l"
      elif awk "BEGIN{exit !($l > 4)}" && [ "${cap:-1}" != 1 ]; then docker update --cpus 1 $h >/dev/null && cap=1 && log "CAP 1 load=$l"; fi
    fi
  done
}

rm -f data/primary.done
guard & GPID=$!
if [ -n "$(harness_ids)" ]; then
  log "TAKEOVER: waiting for the running harness container to exit ($(harness_ids | tr '\n' ' '))"
  while [ -n "$(harness_ids)" ]; do sleep 30; done
  log "TAKEOVER: earlier run exited; status e3 $(python3 scripts/trial_status.py e3), e4 $(python3 scripts/trial_status.py e4)"
fi
rc=0
for e in ${@:-e3 e4}; do
  case $e in e4) d=e4-delete;; e3) d=e3-leak;; esac
  read -r fin exp < <(python3 scripts/trial_status.py $e)
  if [ "$fin" -ge "$exp" ]; then log "SKIP $e: already finished ($fin/$exp)"; continue; fi
  log "START $e at $(git rev-parse HEAD) on image $(docker image inspect $HARNESS_IMAGE --format '{{.Id}}' | cut -c1-19) ($fin/$exp finished)"
  stuck=0; attempt=0; wait_s=${BACKOFF_S:-60}
  while :; do
    attempt=$((attempt + 1))
    docker compose -p mge-e2e5 run --rm -T -e OMP_NUM_THREADS=2 -e MKL_NUM_THREADS=2 -e TOKENIZERS_PARALLELISM=false \
      harness python $d/run.py --config $d/config.yaml >> data/primary-$e.out 2>&1
    rc=$?
    read -r fin2 exp < <(python3 scripts/trial_status.py $e)
    if [ $rc = 0 ] && [ "$fin2" -ge "$exp" ]; then log "$e done ($fin2/$exp)"; break; fi
    [ $rc = 0 ] && rc=3   # exit 0 but trials missing: not done
    if [ "$fin2" -gt "$fin" ]; then stuck=0; wait_s=${BACKOFF_S:-60}; else stuck=$((stuck + 1)); fi
    log "$e attempt $attempt failed (exit $rc; $fin -> $fin2 of $exp finished; $stuck in a row without progress)"
    fin=$fin2
    if [ $stuck -ge 3 ]; then log "STOP: $e made no progress in 3 attempts in a row"; break; fi
    log "$e resuming in $((wait_s / 60)) min"; sleep $wait_s
    wait_s=$((wait_s * 2)); [ $wait_s -gt 1800 ] && wait_s=1800
  done
  log "END $e exit=$rc"
  [ $rc != 0 ] && { log "STOP: $e failed, not starting the next run"; break; }
done
docker compose -p mge-e2e5 down >> $LOG 2>&1
touch data/primary.done; kill $GPID 2>/dev/null
log "ALL DONE, stack down"
