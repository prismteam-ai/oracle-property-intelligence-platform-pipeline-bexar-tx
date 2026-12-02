"""Start a command in its own session (survives the starting shell and its process group).
Usage: run_detached.py <log-file> <command> [args...]; prints the PID."""
import subprocess, sys
log = open(sys.argv[1], "ab")
p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
print(p.pid)
