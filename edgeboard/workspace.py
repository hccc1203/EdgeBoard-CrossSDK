"""Local board preference and the last successful deployment for each project."""
import ipaddress
import json
import os
from pathlib import Path
import shutil
import tempfile

from . import build, collect, operations, store


def read_state():
    path = store.home() / "workspace.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("deployments", {}), dict):
        raise ValueError(f"请检查本机配置 {path}")
    return data


def save_state(data):
    store.home().mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=store.home(), delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(f.name, store.home() / "workspace.json")


def address(value):
    """Bare IPv4 uses the competition image login. Keep SSH aliases unchanged."""
    value = value.strip()
    target = value.rsplit("@", 1)[-1]
    if all(c.isdigit() or c == "." for c in target):
        ipaddress.IPv4Address(target)
        if "@" not in value:
            value = "edgeboard@" + value
    return collect.host(value)


def set_board(value):
    data = read_state()
    if value:
        data["board"] = address(value)
    else:
        data.pop("board", None)
    save_state(data)


def board():
    value = read_state().get("board")
    if not value:
        raise ValueError("尚未设置默认板卡，请运行 edgeboard menu 选择 6，或指定 --host")
    return collect.host(value)


def new_project(dest):
    source = build.PROJECT / "templates/smartcar"
    dest = dest.expanduser().absolute()
    if dest.is_symlink() or dest.exists():
        raise ValueError(f"目录已存在，请换一个新目录：{dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "project"
        folder.mkdir()
        for item in ("CMakeLists.txt", "main.cpp", "lane.h", ".gitignore"):
            shutil.copy2(source / item, folder / item)
        for item in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            shutil.copy2(build.PROJECT / item, folder / item)
        folder.rename(dest)
    return dest


def executable(root):
    folder = Path.cwd() / "build-arm64" / root.name
    if not (Path.cwd() / "CMakeLists.txt").is_file() or not folder.is_dir():
        raise ValueError("请先进入工程根目录执行 edgeboard build，或指定要上传的文件路径")
    matches = []
    for path in folder.rglob("*"):
        if ("CMakeFiles" in path.relative_to(folder).parts or path.is_symlink()
                or not path.is_file() or ".so" in path.name or not os.access(path, os.X_OK)):
            continue
        try:
            build.arm64(path)
        except ValueError:
            continue
        matches.append(path)
    if len(matches) != 1:
        raise ValueError(f"找到 {len(matches)} 个 ARM64 程序，请使用 edgeboard deploy <文件路径> 明确指定")
    return matches[0]


def deploy(root, machine, artifact, directory):
    if artifact is None:
        artifact = executable(root)
    with collect.connection(machine):
        operations.deploy(root, machine, artifact, directory)
    print(f"已上传 {machine}:{directory}/{artifact.name}，未启动程序。")
    if ".so" not in artifact.name and os.access(artifact, os.X_OK):
        data = read_state()
        data.setdefault("deployments", {})[str(Path.cwd())] = {
            "board": machine, "directory": directory, "binary": artifact.resolve().name
        }
        save_state(data)


def run(machine, binary, directory):
    if not binary:
        last = read_state().get("deployments", {}).get(str(Path.cwd()))
        if not last:
            raise ValueError("当前目录没有部署记录，请先执行 edgeboard deploy 或指定程序名")
        if machine != last["board"] or (directory and directory != last["directory"]):
            raise ValueError("目标与上次部署不同，请重新部署或明确指定要运行的程序名")
        binary, directory = last["binary"], last["directory"]
    print(f"正在运行 {machine}:{directory or 'edgeboard/build'}/{binary}", flush=True)
    operations.run(machine, directory or "edgeboard/build", binary)
