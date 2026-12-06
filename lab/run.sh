#!/bin/bash
# Runs the experiment queue on this machine (a fanless MacBook Air) and keeps it from overheating:
#   - the health sampler (lab/health_log.py: battery temperature, thermal pressure, load) if it is not running yet,
#   - the runner on all cores (performance and efficiency; since 2026-12-06), nice 10, evaluations on 3 processes, no idle sleep
#     while it runs, no ladder loop afterwards (it exits when the queue is empty),
#   - the thermal guard (lab/thermal_guard.py): under heavy thermal pressure for 1 min it moves the run to the efficiency cores
#     (back after 1 min at moderate or below); it pauses everything above MAX °C of battery, resumes at RESUME °C.
#
#   lab/run.sh [MAX] [RESUME]               defaults 35 34 (battery temperature, °C; the battery idles at about 30.6 on AC)
#   LAB_QOS=bg lab/run.sh                   the coolest setting before 2026-12-06: the runner on the efficiency cores only
#                                           (background mode, taskpolicy -b; the trainer and the estimates still leave it)
#
# Stop: pkill -f lab/exp_runner.py   (the runner ends its trainer and evaluations, the running run resumes at the next start;
#   the guard resumes any paused process and exits on its own)
set -e
cd "$(dirname "$0")/.."
if [ "${SOCCER_LAB_HERE:-}" != 1 ]; then              # started in a git worktree: the lab lives in the main checkout (lab/home.py)
    MAIN=$(python3 lab/home.py --main 2>/dev/null || true)
    if [ -n "$MAIN" ] && [ "$(cd "$MAIN" && pwd -P)" != "$(pwd -P)" ]; then
        echo "lab: $(pwd) is a worktree; the lab lives in the main checkout, running there: lab/run.sh $* (SOCCER_LAB_HERE=1 to run here)" >&2
        SOCCER_LAB_HERE=1 exec "$MAIN/lab/run.sh" "$@"
    fi
fi
MAX=${1:-35}
RESUME=${2:-34}
QOS=${LAB_QOS:-fg}
BG=()
[ "$QOS" = bg ] && BG=(taskpolicy -b)
mkdir -p logs
PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python            # the installed project (lab/SETUP.md)
if "$PY" lab/procs.py runner-alive; then echo "a runner is already running (logs/runner.pid)"; exit 1; fi
pgrep -f lab/health_log.py >/dev/null || nohup nice -n 10 "$PY" lab/health_log.py >/dev/null 2>&1 &
SOCCER_PROCS=3 nohup caffeinate -i "${BG[@]}" nice -n 10 "$PY" lab/exp_runner.py --viewer >> logs/runner.out 2>&1 &
sleep 3
nohup nice -n 5 "$PY" lab/thermal_guard.py --max "$MAX" --resume "$RESUME" --qos "$QOS" >> logs/thermal_guard.out 2>&1 &
echo "runner started on $([ "$QOS" = bg ] && echo "the efficiency cores" || echo "all cores") (thermal guard: efficiency cores under heavy thermal pressure; pause above $MAX °C, resume at $RESUME °C)"
