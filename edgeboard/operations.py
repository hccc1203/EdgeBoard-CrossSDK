"""Model linking, explicit deployment and remote execution."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from . import build, collect


def prepare(root, model):
    model = model.resolve()
    objects = ("lib0.o", "devc.o")
    with tempfile.TemporaryDirectory(dir=model) as tmp:
        tmp = Path(tmp)
        with tarfile.open(model / "nms.tar") as archive:
            for obj in objects:
                members = [m for m in archive if Path(m.name) == Path(obj)]
                if len(members) != 1 or not members[0].isfile():
                    raise ValueError(f"模型包内需要唯一的 {obj}")
                with archive.extractfile(members[0]) as src, (tmp / obj).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                build.arm64(tmp / obj)
        out = tmp / "nms.tar.so"
        subprocess.run([root / "toolchain/bin/aarch64-linux-gnu-g++",
                        f"--sysroot={root}/sysroot", f"-B{root}/sysroot/usr/lib/aarch64-linux-gnu/",
                        "-shared", "-fPIC", "-o", out,
                        *(tmp / obj for obj in objects)], env=build.environment(root), check=True)
        build.inspect(root, out)
        out.replace(model / out.name)


def remote_path(value):
    if not re.fullmatch(r"[a-zA-Z0-9_/][a-zA-Z0-9._/-]*", value) or ".." in Path(value).parts:
        raise ValueError("板端路径仅支持英文、数字、点、下划线、连字符与斜线，不允许 ..")
    return value


def deploy(root, machine, artifact, directory):
    artifact = artifact.resolve()
    remote_path(artifact.name)
    remote_path(directory)
    build.inspect(root, artifact)
    info = collect.board_info(machine)
    meta = json.loads((root / "manifest.json").read_text())
    for key in ("firmware", "libc"):
        if meta.get(key) not in (None, "unknown", "local", info[key]):
            raise ValueError(f"板卡 {key} 与 SDK 不匹配: {info[key]} / {meta[key]}")
    collect.remote(machine, f"mkdir -p -- {directory}")
    subprocess.run(["rsync", *collect.rsync_shell(), "-pt", "--", artifact, f"{machine}:{directory}/"], check=True)


def run(machine, directory, binary):
    if Path(binary).name != binary:
        raise ValueError("请提供程序文件名")
    collect.remote(machine, f"cd {remote_path(directory)} && exec ./{remote_path(binary)}", False)
