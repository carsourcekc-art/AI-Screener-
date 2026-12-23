#!/usr/bin/env bash
set -euo pipefail
umask 077
if [[ -z "${BACKTEST_DRIVE_CONFIG:-}" && ( -z "${BACKTEST_DRIVE_CREDENTIALS:-}" || -z "${BACKTEST_PARITY_CONFIG:-}" ) && -n "${SCREENER_DRIVE_RCLONE_CONFIG:-}" ]]; then
  export BACKTEST_DRIVE_CONFIG="$SCREENER_DRIVE_RCLONE_CONFIG"
  export BACKTEST_RCLONE_REMOTE="screener:"
fi
unset SCREENER_DRIVE_RCLONE_CONFIG
if [[ -n "${BACKTEST_DRIVE_CONFIG:-}" ]]; then
  export RCLONE_CONFIG="$(mktemp)"
  trap 'rm -f "$RCLONE_CONFIG"' EXIT
  printf '%s\n' "$BACKTEST_DRIVE_CONFIG" > "$RCLONE_CONFIG"
  unset BACKTEST_DRIVE_CONFIG BACKTEST_DRIVE_CREDENTIALS BACKTEST_PARITY_CONFIG
  if ! command -v rclone >/dev/null; then sudo apt-get install -y -qq rclone; fi
  python csv_parity/rclone_parity.py "$@"
elif [[ -n "${BACKTEST_DRIVE_CREDENTIALS:-}" && -n "${BACKTEST_PARITY_CONFIG:-}" ]]; then
  python csv_parity/parquet_csv_parity.py "$@"
else
  echo "No backtest-capable Drive credential is configured in this repository. The daily OIDC upload gateway does not implement historical reads."
  exit 1
fi

