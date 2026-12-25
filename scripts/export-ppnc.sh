#!/bin/sh
# Run on the board, then copy the entire output directory to the workstation.
set -eu
export LC_ALL=C
umask 077
dest=$(mktemp -d "$HOME/edgeboard-ppnc.XXXXXX")
{
    uname -m
    getconf GNU_LIBC_VERSION
    if command -v g++ >/dev/null; then g++ -dumpfullversion; else echo unknown; fi
    grep '^AP_VERSION_ID=' /etc/os-release || echo AP_VERSION_ID=unknown
    /lib/ld-linux-aarch64.so.1 --list /usr/local/lib/ppnc/libppnc_runtime.so
} > "$dest/board.txt"
awk '$2 == "=>" && $3 ~ /^\// {print $1, $3}' "$dest/board.txt" |
while read -r name path; do
    case "$name" in */*|.*|-*) exit 1;; esac
    cp -L -- "$path" "$dest/$name"
done
echo "Copy this directory: $dest"
