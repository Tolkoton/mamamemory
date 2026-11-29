#!/usr/bin/env bash
# A long run of the owner's operator writes its answer whatever way it ends (board 606).
#
#   bash .claude/unattended/operator_long_run.sh [--detach] <answer.md> <log> -- <command> [args…]
#
# Runs <command> with its output appended to <log>, and on ANY exit — success, failure, the command killed, this
# wrapper stopped by TERM/INT/HUP — writes <answer.md>: the command, the exit code, the start and the end, and the
# last 40 lines of the log. <answer.md> is the answer the waiting session reads: `~/sonko/done/<request name>.md`.
# --detach starts the same thing in a new session (setsid nohup) and returns at once: the operator's own tool may
# end its call after 30 minutes and must not take the run with it.
#
# WHY. 2026-11-26 the run `2026-11-26-mamamemory-e2e-seam-2-run` (141 tests × 3) died at 11:23, exactly 30 minutes
# in, on the operator tool's own timeout; no answer was written, and the session that waited for it stood 27 hours
# (tasks/done/606-owner-reached-without-halt-marker/task.md).
#
# Limit: SIGKILL of the wrapper itself cannot be caught — then no answer is written; the watchdog's deadline
# (`Дедлайн:` in the request, docs/session-watchdog.md) is what wakes the session then.
# Exit: the command's own exit code (143 on TERM, 130 on INT, 129 on HUP); 2 on a usage error.
set -u

usage() { echo "usage: operator_long_run.sh [--detach] <answer.md> <log> -- <command> [args…]" >&2; exit 2; }
detach=0
if [ "${1:-}" = "--detach" ]; then detach=1; shift; fi
[ $# -ge 4 ] && [ "$3" = "--" ] && [ -n "$1" ] && [ -n "$2" ] || usage
answer="$1"; log="$2"; shift 3
answer="${answer/#\~/$HOME}"; log="${log/#\~/$HOME}"
mkdir -p -- "$(dirname -- "$answer")" "$(dirname -- "$log")" || exit 2

if [ "$detach" = 1 ]; then
  setsid nohup bash "${BASH_SOURCE[0]}" "$answer" "$log" -- "$@" >/dev/null 2>&1 </dev/null &
  echo "STARTED pid $! — the answer will be $answer, the log $log"
  exit 0
fi

started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
command_line="$(printf '%q ' "$@")"
child=""

write_answer() {
  local code="$1" scratch="$answer.tmp.$$"
  {
    echo "# Відповідь обгортки: $(basename -- "$answer" .md)"
    echo
    echo "- Команда: \`${command_line% }\`"
    echo "- Код виходу: $code$( [ "$code" = 0 ] && echo " (успіх)" || echo " (невдача або обрив)")"
    echo "- Почато: $started; скінчено: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "- Лог: \`$log\`"
    echo
    echo "## Хвіст логу (40 рядків)"
    echo
    echo '```text'
    tail -n 40 -- "$log" 2>/dev/null
    echo '```'
  } >"$scratch" && mv -f -- "$scratch" "$answer"
}

stop() {  # a signal to the wrapper: stop the command too, then the EXIT trap writes the answer
  [ -n "$child" ] && kill -TERM "$child" 2>/dev/null
  exit "$1"
}
trap 'write_answer $?' EXIT
trap 'stop 143' TERM
trap 'stop 130' INT
trap 'stop 129' HUP

echo "=== operator_long_run.sh $started: ${command_line% }" >>"$log"
"$@" >>"$log" 2>&1 &
child=$!
wait "$child"
code=$?
exit "$code"
