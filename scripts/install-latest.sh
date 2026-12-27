#!/usr/bin/env bash
# Install or upgrade pdfannex-paperless from the latest GitHub release into TEXMFHOME.
set -euo pipefail

confirm() {
  local answer
  if ! { : < /dev/tty; } 2>/dev/null; then
    echo "install-latest.sh: no terminal to confirm on; pass --yes to skip" >&2
    exit 1
  fi
  declare -f main confirm check_prerequisites connect ask_token check_server cleanup | if command -v less >/dev/null; then less; else cat; fi
  printf 'Install the latest pdfannex-paperless release as shown? [y/N] ' > /dev/tty
  read -r answer < /dev/tty
  [[ "$answer" == [yY] ]] || { echo "Nothing was changed."; exit 1; }
}

# Names everything that is missing at once, before anything is changed.
check_prerequisites() {
  local tool style="" version="" missing=0
  local core='curl -fsSL https://github.com/nocona71/pdfannex/releases/latest/download/install-latest.sh | bash'
  for tool in curl unzip zipinfo; do
    command -v "$tool" >/dev/null || { missing=1; printf 'Missing: %s\n' "$tool"; }
  done
  for tool in kpsewhich mktexlsr texlua; do
    command -v "$tool" >/dev/null || { missing=1; printf 'Missing: %s (part of TeX Live)\n' "$tool"; }
  done
  if command -v kpsewhich >/dev/null; then
    style="$(kpsewhich pdfannex.sty || true)"
    [[ -z "$style" ]] ||
      version="$(sed -n 's/^\\ProvidesPackage{pdfannex}\[[^]]* v\([0-9][0-9.]*\).*/\1/p' "$style")"
    if [[ -z "$style" ]]; then
      missing=1
      printf 'Missing: pdfannex 0.9.0 or later. To install it, run:\n  %s\n' "$core"
    elif [[ "$version" =~ ^0\.[0-8]\. ]]; then
      missing=1
      printf 'Too old: pdfannex %s; 0.9.0 or later is needed. To upgrade it, run:\n  %s\n' "$version" "$core"
    fi
  fi
  if ((missing)); then
    echo "pdfannex-paperless needs these. Install them, then run this command again. Nothing was changed."
    return 1
  fi
}

tmp=""
tty_state=""

cleanup() {
  [[ -z "$tty_state" ]] || stty "$tty_state" < /dev/tty
  [[ -z "$tmp" ]] || rm -rf -- "$tmp"
}

# Reads $token from the terminal on descriptor 3, showing one * per character.
ask_token() {
  local char
  token=""
  # Echo goes off before the prompt and stays off, so a pasted token never shows.
  tty_state="$(stty -g <&3)"
  stty -echo -icanon min 1 time 0 <&3
  printf 'API token (in Paperless-ngx under your user name > My Profile): ' >&3
  while IFS= read -r -n 1 char <&3; do
    case "$char" in
      ""|$'\r') break ;;
      $'\177'|$'\b')
        [[ -z "$token" ]] || { token="${token%?}"; printf '\b \b' >&3; } ;;
      [[:cntrl:]]) ;;
      *) token+="$char"; printf '*' >&3 ;;
    esac
  done
  stty "$tty_state" <&3
  tty_state=""
  printf '\n' >&3
}

# Succeeds if the server at $1 accepts token $2; otherwise says why not.
check_server() {
  local http status=0
  # The resolver accepts the same characters.
  if [[ ! "$1" =~ ^[Hh][Tt][Tt][Pp][Ss]?://[^/] || "$1" == *[[:space:]\"\\@?#]* ]]; then
    echo "The address must look like https://host or https://host/path."
    return 1
  fi
  if [[ ! "$2" =~ ^[A-Za-z0-9._~+/=-]+$ ]]; then
    echo "The token is empty or contains characters that a token cannot have."
    return 1
  fi
  # curl reads the token from its input, which keeps it out of the process list.
  http="$(printf 'url = "%s/api/documents/?page_size=1&fields=id"\nheader = "Authorization: Token %s"\nheader = "Accept: application/json"\n' "$1" "$2" |
    curl -q --config - --silent --globoff --proto '=http,https' --max-time 20 \
      --output "$tmp/answer" --write-out '%{http_code}')" || status=$?
  case "$status:$http" in
    0:200)
      grep -q '"results"' "$tmp/answer" && return 0
      echo "The server answered, but not like Paperless-ngx. Check the address." ;;
    0:401) echo "The server rejected the token." ;;
    0:403) echo "The token's user may not read documents." ;;
    0:3??) echo "The server redirects to another address. Enter the final address." ;;
    0:*) echo "The server answered with HTTP status $http. Check the address." ;;
    6:*) echo "The server name was not found." ;;
    7:*) echo "The server refused the connection." ;;
    28:*) echo "The server did not answer in time." ;;
    60:*) echo "The server's TLS certificate is not trusted." ;;
    *) echo "The connection failed (curl exit $status)." ;;
  esac
  return 1
}

# Offers to save the server address and token, unless they are already set.
connect() {
  local config="${PDFANNEX_PAPERLESS_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/pdfannex-paperless/config}"
  local help=https://github.com/nocona71/pdfannex-paperless#connect-to-your-server
  local answer url token problem
  [[ -z "${PDFANNEX_PAPERLESS_URL:-}${PDFANNEX_PAPERLESS_TOKEN:-}" ]] || return 0
  [[ ! -e "$config" && ! -L "$config" ]] || return 0
  if [[ "$1" == ask ]]; then
    exec 3<> /dev/tty
    printf 'Connect to your Paperless-ngx server now? [y/N] ' >&3
    read -r answer <&3 || answer=""
    while [[ "$answer" == [yY] ]]; do
      printf 'Server address (such as https://paperless.example.org): ' >&3
      read -r url <&3 || break
      while [[ "$url" == */ ]]; do url="${url%/}"; done
      ask_token
      if problem="$(check_server "$url" "$token")"; then
        (umask 077
          mkdir -p -- "$(dirname -- "$config")"
          printf 'url = %s\ntoken = %s\n' "$url" "$token" > "$config")
        printf 'Connected. Saved to %s, readable only by you.\n' "$config"
        [[ "$url" != [Hh][Tt][Tt][Pp]:* ]] ||
          echo "Note: with an http:// address the token is sent unencrypted."
        return 0
      fi
      printf '%s Nothing was saved.\nTry again? [y/N] ' "$problem" >&3
      read -r answer <&3 || break
    done
  fi
  printf 'Before the first build, put your server address and token in\n%s\nSee %s\n' "$config" "$help"
}

# Keep execution inside a function so a truncated piped download cannot run it.
main() {
  local base=https://github.com/nocona71/pdfannex-paperless/releases/latest/download
  local file mode=skip
  check_prerequisites >&2 || exit 1
  case "${1:-}" in
    "") confirm; mode=ask ;;
    --yes) ;;
    *) echo "usage: install-latest.sh [--yes]" >&2; exit 2 ;;
  esac
  [[ $# -le 1 ]] || { echo "usage: install-latest.sh [--yes]" >&2; exit 2; }

  trap cleanup EXIT
  tmp="$(mktemp -d)"
  for file in pdfannex-paperless.tds.zip install-texmfhome-tds.sh; do
    curl -fsSL -o "$tmp/$file" "$base/$file"
  done
  # Check the archive before removing a working installation.
  unzip -tqq "$tmp/pdfannex-paperless.tds.zip"
  # "no recorded installation" is expected the first time.
  bash "$tmp/install-texmfhome-tds.sh" uninstall pdfannex-paperless || true
  bash "$tmp/install-texmfhome-tds.sh" install "$tmp/pdfannex-paperless.tds.zip"
  connect "$mode"
}

main "$@"
