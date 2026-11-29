#!/bin/bash
# Installs the CLOSING WATCH (ARCHITECT 2026-10-09, addendum 21 item 3, C2/C7; addendum 22, 380.2) as ONE launchd
# job on the LAPTOP for the three model families (MLB, NFL, SOCCER): `python cli.py closing-watch` every minute
# (StartInterval 60). The watch decides from the stored schedule with no network; at T-35 of a family's earliest
# unstarted start time it starts `closing-run` for the games within the 10 minutes after it. It places nothing, and
# its one read of Kalshi's trading API is the day's unit, on a day a slate or a closing runs (ARCHITECT 2026-11-25,
# addendum 547 item 4). The host runs its own unit, sp-closing-watch.timer and sp-closing-watch.service (NFL, SOCCER),
# installed by the host's own deploy/hosting/install.sh; this script installs the laptop's job alone.
# The operator installs it, on the architect's word. Nothing installs itself, and --uninstall is the off switch
# (it also removes #370's MLB-only job, com.sportspredictor.mlbclosingwatch, if one is there).
#
# 380.2 (ARCHITECT): "The setup script reads each required setting where the launched job will find it: the
# checkout's .env or host.env, never the installing shell. A setting present only in the shell refuses the install,
# naming it. [...] No value is written into the plist, and none is printed. The script proves it: it runs the run's
# own refusal checks in the environment the launched job will have, and refuses to install on any refusal." And M2
# for the phone: "At install the script sends one test page through the card topic and says what the operator
# should have seen on his phone."
# D1 (ARCHITECT 2026-10-09, addendum 23): "M1 at install: the setup script makes one mirror push in the launched
# environment, label install, and refuses to install if it fails."
#
# Addendum 45 P5 (ARCHITECT 2026-10-12): "The laptop's setup script takes the families, and the plist, its preflight,
# its test page and its closing words all carry them. After the flip the laptop's watch covers MLB and nothing else,
# and only while an MLB game remains in the season." --family is repeatable (MLB, NFL, SOCCER); none given means the
# three, named in the plist all the same. P1: SP_EXPORTS_MIRROR_ROLE (laptop here) is a required setting.
#
# Usage:   bash scripts/setup_closing_watch.sh [--family MLB] [--family NFL] [--family SOCCER]
# Remove:  bash scripts/setup_closing_watch.sh --uninstall

set -euo pipefail

# --- resolve paths (run from the repo root, or it figures it out) ---
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${REPO_DIR}/venv/bin/python"
CLI="${REPO_DIR}/cli.py"
CLOSING="${REPO_DIR}/deploy/hosting/closing.py"
LOG_DIR="${REPO_DIR}/logs"
LABEL="com.sportspredictor.closingwatch"
OLD_LABEL="com.sportspredictor.mlbclosingwatch"
PLIST_DIR="${HOME}/Library/LaunchAgents"
PLIST="${PLIST_DIR}/${LABEL}.plist"
OLD_PLIST="${PLIST_DIR}/${OLD_LABEL}.plist"
INTERVAL_S=60
REQUIRED="SP_EXPORTS_MIRROR_REMOTE SP_EXPORTS_MIRROR_ROLE NTFY_CARD_TOPIC"

if [[ "${1:-}" == "--uninstall" ]]; then
  launchctl unload "${PLIST}" 2>/dev/null || true
  rm -f "${PLIST}"
  echo "removed ${LABEL}"
  if [[ -f "${OLD_PLIST}" ]]; then
    launchctl unload "${OLD_PLIST}" 2>/dev/null || true
    rm -f "${OLD_PLIST}"
    echo "removed ${OLD_LABEL} (#370's MLB-only watch)"
  fi
  echo "✓ closing watch uninstalled (no more ticks; nothing else changed)."
  exit 0
fi

# P5: the families, in the order given, each once.
FAMILIES=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --family)
      fam="$(printf '%s' "${2:-}" | tr '[:lower:]' '[:upper:]')"
      case "${fam}" in
        MLB|NFL|SOCCER) ;;
        *) echo "✗ --family takes MLB, NFL or SOCCER (got '${2:-}')"; exit 2 ;;
      esac
      if [[ ! " ${FAMILIES[*]:-} " == *" ${fam} "* ]]; then FAMILIES+=("${fam}"); fi
      shift 2 ;;
    *) echo "✗ unknown argument '$1' (usage: --family MLB|NFL|SOCCER, repeatable; or --uninstall)"; exit 2 ;;
  esac
done
if [[ ${#FAMILIES[@]} -eq 0 ]]; then FAMILIES=(MLB NFL SOCCER); fi
FAMILY_ARGS=()
PLIST_FAMILIES=""
for fam in "${FAMILIES[@]}"; do
  FAMILY_ARGS+=(--family "${fam}")
  PLIST_FAMILIES="${PLIST_FAMILIES}        <string>--family</string>
        <string>${fam}</string>
"
done
FAMILY_LIST="$(IFS=,; echo "${FAMILIES[*]}" | sed 's/,/, /g')"
HAS_MLB=0
OTHERS=""
for fam in "${FAMILIES[@]}"; do
  if [[ "${fam}" == "MLB" ]]; then
    HAS_MLB=1
  else
    OTHERS="${OTHERS:+${OTHERS} and }${fam}"
  fi
done

mkdir -p "${LOG_DIR}" "${PLIST_DIR}"

if [[ ! -x "${PYTHON}" ]]; then
  echo "✗ venv python not found at ${PYTHON}"
  echo "  Activate/create your venv first, or edit PYTHON in this script."
  exit 1
fi

# The environment the launched job will have: launchd starts it with no shell profile, so none of the installing
# shell's variables. Only these few, never a setting.
launched_env() {
  env -i HOME="${HOME}" USER="${USER:-}" LOGNAME="${LOGNAME:-${USER:-}}" PATH="/usr/bin:/bin:/usr/sbin:/sbin" \
    "$@"
}

# 380.2: the required settings the INSTALLING shell has set (names only; never a value).
SHELL_SET=""
for name in ${REQUIRED}; do
  if [[ -n "${!name:-}" ]]; then
    SHELL_SET="${SHELL_SET:+${SHELL_SET},}${name}"
  fi
done

# The run's own refusal checks (deploy/hosting/closing.py preflight: a backup folder under data/, SP_SKIP_FAMILIES
# naming a family, SP_EXPORTS_MIRROR_REMOTE unset (M1), SP_EXPORTS_MIRROR_ROLE unset or neither host nor laptop
# (addendum 45 P1), NTFY_CARD_TOPIC unset (C6)) for the families given (P5), in the launched environment,
# from the checkout's working directory, plus "set only in the installing shell".
if ! (cd "${REPO_DIR}" && launched_env "${PYTHON}" "${CLOSING}" preflight --shell-set "${SHELL_SET}" --expect-role laptop "${FAMILY_ARGS[@]}"); then
  echo "✗ REFUSED: the closing watch is not installed (a closing run would refuse in the launched environment)."
  echo "  Put each setting in ${REPO_DIR}/.env (or host.env), never only in your shell, then run this script again."
  exit 2
fi

# M2 for the phone (380.2), BEFORE loading: a closing run that cannot page is not a success (C6).
if (cd "${REPO_DIR}" && launched_env "${PYTHON}" "${CLOSING}" test-page "${FAMILY_ARGS[@]}"); then
  PAGE_RESULT="accepted by ntfy"
else
  echo "✗ REFUSED: ntfy did not accept the test page through the card topic (NTFY_CARD_TOPIC; value not shown)."
  echo "  A closing run that cannot page is not a success, so the watch is not installed. Check the topic, then rerun."
  exit 2
fi

# D1 (addendum 23): one exports-mirror push in the launched environment, label install (M1 at install).
if (cd "${REPO_DIR}" && launched_env "${PYTHON}" "${CLOSING}" install-push); then
  PUSH_RESULT="pushed (label install)"
else
  echo "✗ REFUSED: the install push to the exports mirror failed in the launched environment (label install)."
  echo "  A closing run pushes the mirror after its page; fix the push (SP_EXPORTS_MIRROR_REMOTE in .env, the deploy"
  echo "  key, the network), then run this script again. The watch is not installed."
  exit 2
fi

# No value goes into the plist: the job reads the checkout's .env (or host.env) itself.
cat > "${PLIST}" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${PYTHON}</string>
        <string>${CLI}</string>
        <string>closing-watch</string>
${PLIST_FAMILIES}    </array>
    <key>WorkingDirectory</key>
    <string>${REPO_DIR}</string>
    <key>StartInterval</key>
    <integer>${INTERVAL_S}</integer>
    <key>StandardOutPath</key>
    <string>${LOG_DIR}/closing_watch.log</string>
    <key>StandardErrorPath</key>
    <string>${LOG_DIR}/closing_watch.err</string>
</dict>
</plist>
PLISTEOF

if [[ -f "${OLD_PLIST}" ]]; then        # one watch for the families given (C7): #370's MLB-only job goes
  launchctl unload "${OLD_PLIST}" 2>/dev/null || true
  rm -f "${OLD_PLIST}"
  echo "removed ${OLD_LABEL} (#370's MLB-only watch; this one is the laptop's only watch)"
fi
launchctl unload "${PLIST}" 2>/dev/null || true
launchctl load "${PLIST}"
echo "loaded ${LABEL} (closing-watch every ${INTERVAL_S}s for ${FAMILY_LIST})"

# M2 (ARCHITECT 2026-10-08): the screen's test notification, what the operator should have seen, where to allow it.
TEST_TITLE="Closing watch"
TEST_BODY="Test: the closing watch is installed"
if osascript -e "display notification \"${TEST_BODY}\" with title \"${TEST_TITLE}\"" >/dev/null 2>&1; then
  NOTE_RESULT="posted"
else
  NOTE_RESULT="NOT posted (osascript failed)"
fi

echo ""
echo "✓ closing watch installed: every minute, for ${FAMILY_LIST} (SOCCER = PL), and no other family."
echo "  Logs: ${LOG_DIR}/closing_watch.log"
echo "  Test now:  ${PYTHON} ${CLI} closing-watch ${FAMILY_ARGS[*]} --dry-run"
echo "  Uninstall: bash scripts/setup_closing_watch.sh --uninstall"
echo ""
echo "Test page (phone): ${PAGE_RESULT}."
echo "  On your phone, in the ntfy app subscribed to the card topic, you should have seen a page titled"
echo "  \"Closing watch\" reading \"Test: the closing watch is installed (${FAMILY_LIST}). Pages arrive here by T-30.\""
echo "  and ending with the line \"machine: <this machine's role>\" (SP_EXPORTS_MIRROR_ROLE; laptop here)."
echo "  If it did not arrive: open the ntfy app, check you are subscribed to the card topic (the one in .env,"
echo "  NTFY_CARD_TOPIC), and that the app may send notifications."
echo "Install push (exports mirror): ${PUSH_RESULT}."
echo "Test notification (screen): ${NOTE_RESULT}."
echo "  You should have seen a notification titled \"${TEST_TITLE}\" reading \"${TEST_BODY}\" (top right of the screen)."
echo "  If you did not: System Settings → Notifications → Script Editor (osascript posts as Script Editor):"
echo "  turn on Allow notifications, alert style Banners or Alerts; check Focus / Do Not Disturb is off."
echo ""
echo "The watch needs, or no closing runs:"
echo "  1. The laptop awake (a sleeping laptop runs no tick; the lid closed on battery sleeps it)."
if [[ ${HAS_MLB} -eq 1 ]]; then
  echo "  2. For MLB only: VPN on, Tailscale off (the MLB feed: the same network mode as Phase 1 of the morning chain)."
fi
if [[ -n "${OTHERS}" ]]; then
  echo "     ${OTHERS} need neither mode."
fi
