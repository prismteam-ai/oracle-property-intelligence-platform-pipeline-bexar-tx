#!/usr/bin/env bash
# Install (or remove) the hourly job that sends this machine's mined county counts to the Inventory page.
#
#   bash county-coverage/install-autopush.sh               # install: hourly and at login
#
# Or, without a checkout of this repo (any machine with gh signed in):
#   gh api repos/prismteam-ai/meet-backfill-progress-report/contents/county-coverage/install-autopush.sh \
#     -H 'Accept: application/vnd.github.raw' | bash
#   (append "-s -- --dry-run" or "-s -- --uninstall" to bash for the other modes)
#
#   bash county-coverage/install-autopush.sh --dry-run     # check prerequisites, print what would be installed
#   bash county-coverage/install-autopush.sh --uninstall   # remove the job (the pushed file and the clone stay)
#
# Every hour (and at login) the job refreshes a dedicated clone of this repo from origin/main, seeds this machine's
# previous export from the county-coverage-inputs branch (property counts are reused by manifest CID), and runs
#   python3 county-coverage/export_local_inputs.py --push
# which commits county-coverage/local-inputs/<machine-id>.json to that branch only when it changed. The hourly
# County coverage workflow merges every machine's file (merge_inputs.py) into the Inventory page.
#
# macOS: a launchd agent, log in ~/Library/Logs/county-coverage-autopush.log.
# Linux: a systemd user timer (cron when systemd --user is unavailable), log in
#        ~/.local/state/county-coverage-autopush/autopush.log.
#
# Settings (environment variables, read at install time and written into the job):
#   COUNTY_REPAIR_DIR     the county repair job's repair directory (default ~/code/prismteam/county-repair-job/repair)
#   ORACLE_DATA_DIRS      Oracle runtime data directories (team kit skills/use-oracle/runtime/data), colon-separated
#                         (ORACLE_DATA_DIR for one). With it set, the repair directory may be missing: machines that
#                         mine only with the Oracle runtime report their counties, and runs still in progress, too.
#   COVERAGE_MACHINE_ID   this machine's file name on the inputs branch (default: the short host name as a slug)
#   COVERAGE_CLONE_DIR    the job's own clone (default ~/code/prismteam/county-coverage-autopush); never edit in it,
#                         every run resets it to origin/main
#   PYTHON                the python3 with duckdb installed (default: python3 on PATH)
#   COVERAGE_RETIRE_LEGACY=1  only on the machine that pushed the old shared local-inputs.json: delete that file once
#                         this machine's own file is on the branch
set -euo pipefail

REPO=prismteam-ai/meet-backfill-progress-report
LABEL=ai.prismteam.county-coverage-autopush
NAME=county-coverage-autopush
MODE=install
case "${1:-}" in
  --uninstall) MODE=uninstall ;;
  --dry-run) MODE=dry-run ;;
  ""|--install) ;;
  -h|--help) [ -f "$0" ] && sed -n '2,34p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "unknown option $1 (use --dry-run, --uninstall or --help)" >&2; exit 2 ;;
esac

OS=$(uname -s)
CLONE=${COVERAGE_CLONE_DIR:-$HOME/code/prismteam/county-coverage-autopush}
RUNNER=$(dirname "$CLONE")/$NAME.sh
if [ "$OS" = Darwin ]; then
  PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
  LOG=$HOME/Library/Logs/$NAME.log
else
  UNITS=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
  LOG=${XDG_STATE_HOME:-$HOME/.local/state}/$NAME/autopush.log
fi
LOCK=${TMPDIR:-/tmp}
LOCK=${LOCK%/}/$NAME.lock

have_systemd_user() { command -v systemctl >/dev/null && systemctl --user show-environment >/dev/null 2>&1; }

uninstall() {
  if [ "$OS" = Darwin ]; then
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
  else
    if have_systemd_user; then
      systemctl --user disable --now "$NAME.timer" 2>/dev/null || true
      rm -f "$UNITS/$NAME.timer" "$UNITS/$NAME.service"
      systemctl --user daemon-reload || true
    fi
    if command -v crontab >/dev/null && crontab -l 2>/dev/null | grep -q "# $NAME"; then
      crontab -l 2>/dev/null | grep -v "# $NAME" | crontab -
    fi
  fi
  rm -f "$RUNNER"
  echo "Removed the $NAME job. Left in place:"
  echo "  the clone $CLONE (rm -rf it if you like) and the log $LOG"
  echo "  this machine's file on the county-coverage-inputs branch, which still feeds the Inventory page. To retire"
  echo "  this machine for good, delete county-coverage/local-inputs/<machine-id>.json on that branch."
}

if [ "$MODE" = uninstall ]; then uninstall; exit 0; fi

# ---- prerequisites --------------------------------------------------------------------------------------------
problems=()
PY=${PYTHON:-$(command -v python3 || true)}
GH=$(command -v gh || true)
# A version manager (mise, asdf) resolves gh to a versioned install directory that disappears on the next upgrade;
# use its stable shim instead so the hourly job keeps working.
# A shim resolves the tool version from the current directory, so use it only when it works from a directory with
# no project config (the job runs from its own clone); otherwise keep the resolved path and say how to fix it.
for shim in "$HOME/.local/share/mise/shims/gh" "$HOME/.asdf/shims/gh"; do
  case "$GH" in
    */mise/installs/*|*/.asdf/installs/*)
      if [ -x "$shim" ] && (cd / && "$shim" --version >/dev/null 2>&1); then
        GH=$shim
      elif [ -x "$shim" ]; then
        echo "note: $shim does not work outside a project directory, so the job uses $GH, which a gh upgrade" >&2
        echo "      removes. Select gh globally (mise use -g gh / asdf set -u gh <version>) and run this again." >&2
      fi ;;
  esac
done
# gh found as a shim itself (mise/asdf shims on PATH): it must resolve from a directory with no project config too.
case "$GH" in
  */shims/gh)
    (cd / && "$GH" --version >/dev/null 2>&1) || problems+=("$GH works only inside a project that selects gh, but the
     hourly job runs from its own clone. Select gh globally (mise use -g gh / asdf set -u gh <version>), then run this again.") ;;
esac
GIT=$(command -v git || true)
REPAIR=${COUNTY_REPAIR_DIR:-$HOME/code/prismteam/county-repair-job/repair}
ORACLE=""
IFS=: read -r -a oracle_dirs <<< "${ORACLE_DATA_DIRS:-${ORACLE_DATA_DIR:-}}"
for d in ${oracle_dirs[@]+"${oracle_dirs[@]}"}; do
  [ -n "$d" ] || continue
  if [ -d "$d/artifacts/appraisal" ] || [ -d "$d/seeds" ]; then
    d=$(cd "$d" && pwd)
    ORACLE=${ORACLE:+$ORACLE:}$d
  else
    problems+=("$d is not an Oracle runtime data directory (no artifacts/appraisal or seeds inside). Point
     ORACLE_DATA_DIRS at skills/use-oracle/runtime/data, colon-separated for several.")
  fi
done

if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
  problems+=("python3 3.8 or newer is missing. Install it (macOS: xcode-select --install or brew install python;
     Linux: your package manager), or point PYTHON at one.")
elif ! "$PY" -c 'import duckdb' 2>/dev/null; then
  problems+=("The duckdb module is missing from $PY, so property counts would be left out. Install it in a
     virtual environment (system Pythons on Arch, Debian 12+ and Homebrew refuse pip installs) and point PYTHON at it:
       $PY -m venv ~/.local/share/county-coverage-venv
       ~/.local/share/county-coverage-venv/bin/pip install duckdb
       PYTHON=~/.local/share/county-coverage-venv/bin/python   (set it when running this installer)")
fi
[ -n "$GIT" ] || problems+=("git is missing. Install it (macOS: xcode-select --install; Linux: your package manager).")
if [ -z "$GH" ]; then
  problems+=("The GitHub CLI (gh) is missing. Install it (https://cli.github.com), then: gh auth login")
elif ! "$GH" auth status >/dev/null 2>&1; then
  problems+=("gh is not signed in. Run: gh auth login   (GitHub.com, HTTPS, with the repo scope)")
elif [ "$("$GH" api "repos/$REPO" --jq .permissions.push 2>/dev/null)" != true ]; then
  problems+=("Your GitHub account ($("$GH" api user --jq .login 2>/dev/null || echo unknown)) cannot push to $REPO.
     Ask a repo admin for write access, then run this again.")
fi
if [ ! -d "$REPAIR" ] && [ -z "$ORACLE" ] && [ -z "${ORACLE_DATA_DIRS:-${ORACLE_DATA_DIR:-}}" ]; then
  problems+=("No county repair directory at $REPAIR and no ORACLE_DATA_DIRS. Point COUNTY_REPAIR_DIR at this
     machine's county-repair-job/repair directory (e.g. COUNTY_REPAIR_DIR=/data/county-repair-job/repair), or
     ORACLE_DATA_DIRS at its Oracle runtime data directory (skills/use-oracle/runtime/data), and run this again")
fi
if [ ${#problems[@]} -gt 0 ]; then
  echo "Not installed. Fix these first, then run this again:" >&2
  for p in "${problems[@]}"; do echo "  - $p" >&2; done
  # A dry run still shows what it would install when only duckdb is missing (the job itself runs without it).
  if [ "$MODE" != dry-run ] || [ ${#problems[@]} -gt 1 ] || [[ "${problems[0]}" != *duckdb* ]]; then exit 1; fi
  echo >&2
fi

if [ -n "${COVERAGE_MACHINE_ID:-}" ]; then
  RAW_ID=$COVERAGE_MACHINE_ID
elif [ "$OS" = Darwin ]; then
  RAW_ID=$(scutil --get LocalHostName 2>/dev/null || hostname)
else
  RAW_ID=$(hostname)
fi
MACHINE=$(printf '%s' "${RAW_ID%%.*}" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//')
[ -n "$MACHINE" ] || { echo "Cannot derive a machine id; set COVERAGE_MACHINE_ID" >&2; exit 1; }
EXTRA=""
[ "${COVERAGE_RETIRE_LEGACY:-}" = 1 ] && EXTRA=" --retire-legacy"
PATHS="$(dirname "$PY"):$(dirname "$GH"):$(dirname "$GIT"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"

# ---- the job --------------------------------------------------------------------------------------------------
if [ "$OS" = Darwin ]; then LOCKCMD='/usr/bin/lockf -s -t 0 9'
elif command -v flock >/dev/null; then LOCKCMD='flock -n 9'
else LOCKCMD='mkdir "$LOCK.d" 2>/dev/null && trap '\''rmdir "$LOCK.d"'\'' EXIT'
fi

runner() {
  cat <<EOF
#!/usr/bin/env bash
# Generated by county-coverage/install-autopush.sh on $(date '+%F'); re-run that script to change it.
# Hourly and at login: send this machine's mined county counts to county-coverage/local-inputs/$MACHINE.json on the
# county-coverage-inputs branch, which the Inventory page's hourly build merges. Pushes only when the counts changed.
set -uo pipefail
export PATH="$PATHS"
export COUNTY_REPAIR_DIR="$REPAIR" COVERAGE_MACHINE_ID="$MACHINE" ORACLE_DATA_DIRS="$ORACLE"
CLONE="$CLONE"
LOCK="$LOCK"
exec 9>"\$LOCK"
$LOCKCMD || { echo "== \$(date '+%F %T') previous run still going; skipped"; exit 0; }
echo "== \$(date '+%F %T') $MACHINE"
# gh supplies the GitHub credentials for this repo's private clone, without touching the global git config.
g() { git -c credential.helper= -c "credential.helper=!$GH auth git-credential" "\$@"; }
if [ ! -d "\$CLONE/.git" ]; then
  mkdir -p "\$(dirname "\$CLONE")" && g clone -q --depth 1 "https://github.com/$REPO.git" "\$CLONE" || exit 1
fi
cd "\$CLONE" && g fetch -q --depth 1 origin main && git reset -q --hard FETCH_HEAD || exit 1
# Seed the previous export (property counts are reused by CID): this machine's file, else the legacy shared file.
out=county-coverage/local-inputs.json
if g fetch -q --depth 1 origin county-coverage-inputs; then
  git show "FETCH_HEAD:county-coverage/local-inputs/$MACHINE.json" > "\$out.seed" 2>/dev/null \\
    || git show FETCH_HEAD:county-coverage/local-inputs.json > "\$out.seed" 2>/dev/null
  if [ -s "\$out.seed" ]; then mv "\$out.seed" "\$out"; else rm -f "\$out.seed"; fi
fi
"$PY" county-coverage/export_local_inputs.py --push$EXTRA 2>&1 | tail -5
EOF
}

plist() {
  cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$RUNNER</string></array>
<key>StartInterval</key><integer>3600</integer>
<key>RunAtLoad</key><true/>
<key>StandardOutPath</key><string>$LOG</string>
<key>StandardErrorPath</key><string>$LOG</string>
</dict></plist>
EOF
}

service() {
  cat <<EOF
[Unit]
Description=Send this machine's mined county counts to the Inventory page ($REPO)

[Service]
Type=oneshot
ExecStart=/bin/bash $RUNNER
StandardOutput=append:$LOG
StandardError=append:$LOG
EOF
}

timer() {
  cat <<EOF
[Unit]
Description=Hourly and at login: $NAME

[Timer]
OnStartupSec=2min
OnCalendar=hourly
RandomizedDelaySec=5min
Persistent=true

[Install]
WantedBy=timers.target
EOF
}

cron_lines() {
  echo "17 * * * * /bin/bash $RUNNER >> $LOG 2>&1 # $NAME"
  echo "@reboot sleep 120; /bin/bash $RUNNER >> $LOG 2>&1 # $NAME"
}

echo "machine id:   $MACHINE  (file county-coverage/local-inputs/$MACHINE.json on county-coverage-inputs)"
echo "gh login:     $("$GH" api user --jq .login)"
if [ -d "$REPAIR" ]; then
  echo "repair dir:   $REPAIR ($(find "$REPAIR" -mindepth 2 -maxdepth 2 -name convert-full.json | wc -l | tr -d ' ') full conversions)"
else
  echo "repair dir:   none ($REPAIR is missing)"
fi
IFS=: read -r -a oracle_dirs <<< "$ORACLE"
for d in ${oracle_dirs[@]+"${oracle_dirs[@]}"}; do
  echo "oracle data:  $d ($(find "$d/artifacts/appraisal" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l | tr -d ' ') counties)"
done
echo "python:       $PY (duckdb $("$PY" -c 'import duckdb; print(duckdb.__version__)' 2>/dev/null || echo missing))"
echo "clone:        $CLONE"
echo "job script:   $RUNNER"
echo "log:          $LOG"

if [ "$MODE" = dry-run ]; then
  echo; echo "--- $RUNNER"; runner
  if [ "$OS" = Darwin ]; then echo "--- $PLIST"; plist
  elif have_systemd_user; then echo "--- $UNITS/$NAME.service"; service; echo "--- $UNITS/$NAME.timer"; timer
  else echo "--- crontab lines"; cron_lines
  fi
  echo; echo "Dry run: nothing installed."
  exit 0
fi

mkdir -p "$(dirname "$RUNNER")" "$(dirname "$LOG")"
if [ ! -d "$CLONE/.git" ]; then
  "$GIT" -c credential.helper= -c "credential.helper=!$GH auth git-credential" \
    clone -q --depth 1 "https://github.com/$REPO.git" "$CLONE"
fi
runner > "$RUNNER.tmp" && chmod 755 "$RUNNER.tmp" && mv "$RUNNER.tmp" "$RUNNER"
if [ "$OS" = Darwin ]; then
  mkdir -p "$(dirname "$PLIST")"
  plist > "$PLIST"
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"   # RunAtLoad: the first run starts now
  how="launchd agent $LABEL (hourly and at login)"
elif have_systemd_user; then
  mkdir -p "$UNITS"
  service > "$UNITS/$NAME.service"
  timer > "$UNITS/$NAME.timer"
  systemctl --user daemon-reload
  systemctl --user enable --now "$NAME.timer"
  systemctl --user start --no-block "$NAME.service"   # first run now
  how="systemd user timer $NAME.timer (hourly and at login; run 'loginctl enable-linger $USER' to keep it running while logged out)"
elif command -v crontab >/dev/null; then
  { crontab -l 2>/dev/null | grep -v "# $NAME" || true; cron_lines; } | crontab -
  (/bin/bash "$RUNNER" >> "$LOG" 2>&1 &)   # first run now
  how="cron (hourly at :17 and at boot)"
else
  echo "Neither systemd --user nor crontab is available: schedule '/bin/bash $RUNNER' hourly yourself." >&2
  exit 1
fi

echo
echo "Installed: $how. The first run has started."
echo "Follow it:  tail -f $LOG"
echo "Run now:    /bin/bash $RUNNER"
echo "Remove:     bash $CLONE/county-coverage/install-autopush.sh --uninstall"
echo "The Inventory page picks up this machine's counties at the County coverage workflow's next hourly run (:17)."
