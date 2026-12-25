"""Collect PPNC's runtime dependencies omitted from the base development tree."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from . import build, collect, store


PPNC = "usr/local/lib/ppnc/libppnc_runtime.so"
PROBE = collect.BOARD_PROBE + f"""
LC_ALL=C /lib/ld-linux-aarch64.so.1 --list /{PPNC}
"""


def check_ppnc(root):
    sysroot = root / "sysroot"
    runtime = sysroot / PPNC
    if not runtime.exists():
        raise ValueError(f"缺少 {PPNC}")
    report = build.output(root, "aarch64-linux-gnu-readelf", "-d", runtime)
    for name in re.findall(r"\(NEEDED\).*?\[(.*?)\]", report):
        provider = next((sysroot / d / name for d in (*build.LIBDIRS, "usr/local/lib/decryption")
                         if (sysroot / d / name).is_file()), None)
        if not provider:
            raise ValueError(f"PPNC 缺少 {name}，请执行 edgeboard sdk repair --host user@board "
                             "或 edgeboard sdk repair --from-dir <离线目录>")
        build.arm64(provider)


def missing(sysroot, lines):
    result = {}
    for line in lines:
        if "=> not found" in line:
            raise ValueError(f"板端依赖缺失: {line.strip()}")
        match = re.fullmatch(r"\s*([\w.+-]+\.so[\w.-]*)\s+=>\s+(/[\w./+-]+)\s+\(0x[0-9a-fA-F]+\)\s*", line)
        if not match:
            continue
        soname, path = match.groups()
        if ".." in Path(path).parts or not path.startswith(("/lib/", "/usr/lib/", "/usr/local/", "/opt/")):
            raise ValueError(f"不支持的板端依赖路径: {path}")
        if not any((sysroot / d / soname).is_file() for d in (*build.LIBDIRS, "usr/local/lib/decryption")):
            result[soname] = path
    return result


def supplement(root, machine, meta, *, installed=False, offline=None):
    sysroot = root / "sysroot"
    if not (sysroot / PPNC).is_file():
        if installed:
            raise ValueError("此 SDK 未采集 PPNC，不能补采其驱动")
        return
    report = (offline / "board.txt").read_text() if offline else collect.remote(machine, PROBE)
    lines = report.splitlines()
    board = collect.parse_board_info(lines[:4])
    for key in ("firmware", "libc"):
        if meta.get(key) not in (None, "local", "unknown", board[key]):
            raise ValueError(f"板端 {key} 与 SDK 不匹配")
    libs = missing(sysroot, lines[4:])
    if not any("libPVROCL.so" in line for line in lines[4:]):
        runtime = build.output(root, "aarch64-linux-gnu-readelf", "-d", sysroot / PPNC)
        if "[libPVROCL.so]" in runtime:
            raise ValueError("板端没有解析到 PPNC 需要的 libPVROCL.so")
    if not libs:
        print("PPNC 运行库已齐全")
        return
    print("补采 PPNC 依赖:", ", ".join(libs), flush=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)
        if len({Path(path).name for path in libs.values()}) != len(libs):
            raise ValueError("板端依赖存在重名文件")
        if offline:
            for name, path in libs.items():
                source = offline / name
                if source.is_symlink() or not source.is_file():
                    raise ValueError(f"离线目录缺少普通文件 {name}")
                shutil.copyfile(source, stage / Path(path).name)
        else:
            sources = [f"{collect.host(machine)}:{path}" for path in libs.values()]
            subprocess.run(["rsync", *collect.rsync_shell(), "-Lpt", "--", *sources, f"{stage}/"], check=True)
        added = []
        try:
            for soname, path in libs.items():
                src = stage / Path(path).name
                if src.is_symlink() or not src.is_file():
                    raise ValueError(f"未收到板端库 {soname}")
                build.arm64(src)
                # usr/lib is already an -rpath-link directory in the original SDK.
                dest = sysroot / "usr/lib" / soname
                os.link(src, dest)
                added.append(dest)
            if installed:
                store.seal(root, meta)
        except BaseException:
            for dest in added:
                dest.unlink(missing_ok=True)
            raise


def repair(root, machine, *, offline=None):
    supplement(root, machine, store.verify(root), installed=True, offline=offline)
    print("SDK 校验完成，可重新执行 edgeboard build")
