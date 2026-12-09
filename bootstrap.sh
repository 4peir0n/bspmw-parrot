#!/bin/sh
set -eu

REPO_URL="${REPO_URL:-https://github.com/4peir0n/bspmw-parrot.git}"
REPO_DIR="${REPO_DIR:-$HOME/bspmw-parrot}"

if ! command -v git >/dev/null 2>&1; then
    echo "[!] git is required. Install it first: sudo apt-get install -y git"
    exit 1
fi

if [ -d "$REPO_DIR/.git" ]; then
    echo "[*] Updating existing clone at $REPO_DIR"
    git -C "$REPO_DIR" pull --ff-only
else
    echo "[*] Cloning $REPO_URL"
    git clone --depth=1 "$REPO_URL" "$REPO_DIR"
fi

cd "$REPO_DIR"
chmod +x install.sh
exec ./install.sh "$@"
