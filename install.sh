#!/bin/sh
set -eu
if [ "${1:-}" = --deps ]; then
    sudo apt-get update
    sudo apt-get install -y python3 cmake ninja-build pkg-config rsync openssh-client binutils
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else "Python 3.12+ required")'
project=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$HOME/.local/bin"
dest="$HOME/.local/bin/edgeboard"
if [ -e "$dest" ] && [ "$(readlink "$dest" || true)" != "$project/bin/edgeboard" ]; then
    echo "Refusing to replace $dest" >&2
    exit 1
fi
ln -sfn "$project/bin/edgeboard" "$dest"
echo "Installed $dest"
echo 'If necessary: export PATH="$HOME/.local/bin:$PATH"'
