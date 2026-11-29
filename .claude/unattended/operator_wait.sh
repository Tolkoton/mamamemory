#!/usr/bin/env bash
# Wait for the owner's operator to answer one request; the session that asked is woken by its end (board 605).
#
#   bash .claude/unattended/operator_wait.sh <request name or path> [timeout seconds]
#
# Run it as a background Bash (run_in_background, timeout = the same seconds): when the answer appears the
# command ends, and its notification wakes the session — no one has to type «Сонько відповів».
#
# WHY. upwork-sales-engine 2026-11-24 «чекаю звіт Сонька про вхід в Upwork…» stood 7.6 h, mamamemory
# 2026-11-20 «Чекаю звіту Сонька про четвертий прогін» the same way: the answer lay in done/, and nothing
# woke the session.
#
# The answer is `<stem>.md` in the done folder beside the requests folder. `<stem>.request.md` there is the
# request itself, moved by the operator who took it — not an answer (board 606: the run of 2026-11-26 died
# after it was taken and left only that file). The folder: OPERATOR_DONE_DIR, else the parent of OPERATOR_REQUESTS_DIR
# (environment, else .claude/project.env) + /done. The request name is taken without its folder and its .md.
#
# Prints `ANSWERED <path>` and exits 0 when the answer is there (also when it already was), `TIMEOUT …`
# and exits 1 after the timeout (default 14400 s, four hours), 2 on a usage error. Polls every
# OPERATOR_WAIT_POLL_S seconds (default 30).
set -uo pipefail

usage() { echo "usage: operator_wait.sh <request name or path> [timeout seconds]" >&2; exit 2; }
[ $# -ge 1 ] && [ $# -le 2 ] && [ -n "$1" ] || usage
TIMEOUT="${2:-14400}"
case "$TIMEOUT" in ''|*[!0-9]*) usage ;; esac
POLL="${OPERATOR_WAIT_POLL_S:-30}"
case "$POLL" in ''|*[!0-9]*|0) echo "operator_wait.sh: OPERATOR_WAIT_POLL_S must be a whole number from 1" >&2; exit 2 ;; esac

stem="$(basename -- "$1")"
stem="${stem%.md}"
stem="${stem%.request}"

done_dir="${OPERATOR_DONE_DIR:-}"
if [ -z "$done_dir" ]; then
  requests="${OPERATOR_REQUESTS_DIR:-}"
  if [ -z "$requests" ]; then
    root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
    env_file="$root/.claude/project.env"
    [ -f "$env_file" ] && requests="$(sed -n 's/^OPERATOR_REQUESTS_DIR="\{0,1\}\([^"]*\)"\{0,1\}[[:space:]]*$/\1/p' "$env_file" | tail -n 1)"
  fi
  if [ -z "$requests" ]; then
    echo "operator_wait.sh: no OPERATOR_DONE_DIR and no OPERATOR_REQUESTS_DIR (environment or .claude/project.env): nowhere to wait" >&2
    exit 2
  fi
  requests="${requests/#\~/$HOME}"
  done_dir="$(dirname -- "${requests%/}")/done"
fi
done_dir="${done_dir/#\~/$HOME}"

deadline=$(( $(date +%s) + TIMEOUT ))
while :; do
  if [ -f "$done_dir/$stem.md" ]; then
    echo "ANSWERED $done_dir/$stem.md"
    exit 0
  fi
  now=$(date +%s)
  if [ "$now" -ge "$deadline" ]; then
    echo "TIMEOUT after ${TIMEOUT} s: no $done_dir/$stem.md yet — the operator has not answered; wait again or tell the owner"
    exit 1
  fi
  left=$(( deadline - now ))
  sleep $(( left < POLL ? left : POLL ))
done
