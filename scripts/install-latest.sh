#!/usr/bin/env bash
# Install or upgrade pdfannex-paperless from the latest GitHub release into TEXMFHOME.
set -euo pipefail

confirm() {
  local answer
  if ! { : < /dev/tty; } 2>/dev/null; then
    echo "install-latest.sh: no terminal to confirm on; pass --yes to skip" >&2
    exit 1
  fi
  declare -f main confirm | if command -v less >/dev/null; then less; else cat; fi
  printf 'Install the latest pdfannex-paperless release as shown? [y/N] ' > /dev/tty
  read -r answer < /dev/tty
  [[ "$answer" == [yY] ]] || { echo "Nothing was changed."; exit 1; }
}

# Keep execution inside a function so a truncated piped download cannot run it.
main() {
  local base=https://github.com/nocona71/pdfannex-paperless/releases/latest/download
  local file
  case "${1:-}" in
    "") confirm ;;
    --yes) ;;
    *) echo "usage: install-latest.sh [--yes]" >&2; exit 2 ;;
  esac
  [[ $# -le 1 ]] || { echo "usage: install-latest.sh [--yes]" >&2; exit 2; }

  tmp="$(mktemp -d)"
  trap 'rm -rf -- "$tmp"' EXIT
  for file in pdfannex-paperless.tds.zip install-texmfhome-tds.sh; do
    curl -fsSL -o "$tmp/$file" "$base/$file"
  done
  # Check the archive before removing a working installation.
  unzip -tqq "$tmp/pdfannex-paperless.tds.zip"
  # "no recorded installation" is expected the first time.
  bash "$tmp/install-texmfhome-tds.sh" uninstall pdfannex-paperless || true
  bash "$tmp/install-texmfhome-tds.sh" install "$tmp/pdfannex-paperless.tds.zip"
}

main "$@"
