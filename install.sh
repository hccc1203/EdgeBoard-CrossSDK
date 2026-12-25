#!/bin/sh
set -eu
case "${1:-}" in
    --deps)
    sudo apt-get update
    sudo apt-get install -y python3 cmake ninja-build pkg-config rsync openssh-client binutils
    ;;
    ""|[1-6]|--no-menu) ;;
    *) echo "用法：./install.sh [1-6 | --deps | --no-menu]" >&2; exit 2 ;;
esac
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else "需要 Python 3.12 或更高版本，请参考 docs/wsl.md")'
project=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
link_dir=${EDGEBOARD_BIN_DIR:-"$HOME/.local/bin"}
dest="$link_dir/edgeboard"
if [ "$(readlink "$dest" || true)" != "$project/bin/edgeboard" ]; then
    if [ -e "$dest" ] || [ -L "$dest" ]; then
        echo "保留已有命令 $dest，可使用 ./bin/edgeboard menu 打开本仓库菜单。" >&2
        exit 1
    fi
    mkdir -p "$link_dir"
    ln -s "$project/bin/edgeboard" "$dest"
    echo "已安装 $dest"
fi
case ":$PATH:" in
    *":$link_dir:"*) ;;
    *) echo '安装后若找不到 edgeboard，请执行：export PATH="$HOME/.local/bin:$PATH"' ;;
esac
case "${1:-}" in
    ""|[1-6]) exec "$project/bin/edgeboard" menu "$@" ;;
esac
echo "安装完成，运行 edgeboard menu 打开菜单。"
