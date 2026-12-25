"""Command-line entry points."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

from . import build, collect, drivers, operations, store, workspace


def parser():
    cli = argparse.ArgumentParser(prog="edgeboard", description="EdgeBoard ARM64 交叉编译工具")
    cli.add_argument("--sdk", help="临时使用指定版本")
    actions = cli.add_subparsers(dest="action", required=True)
    wizard = actions.add_parser("menu", help="打开中文交互菜单")
    wizard.add_argument("choice", nargs="?", choices=list("123456"), help="直接进入指定菜单项")
    sdk = actions.add_parser("sdk", help="管理本地 SDK").add_subparsers(dest="operation", required=True)
    create = sdk.add_parser("create")
    source = create.add_mutually_exclusive_group(required=True)
    source.add_argument("--host", help="user@host 或主机别名")
    source.add_argument("--sysroot", type=Path, help="已有板端根目录副本")
    create.add_argument("--toolchain", type=Path, default=store.home() / "toolchain")
    create.add_argument("--name", default="w23.08.3", type=store.name)
    create.add_argument("--include", action="append", default=[], help="额外的板端开发目录，可重复")
    sdk.add_parser("list")
    repair = sdk.add_parser("repair", help="只补采 PPNC 缺失的运行库")
    origin = repair.add_mutually_exclusive_group(required=True)
    origin.add_argument("--host", help="user@host 或主机别名")
    origin.add_argument("--from-dir", type=Path, help="从板端 export-ppnc.sh 导出的目录补采")
    sdk.add_parser("use").add_argument("name")
    remove = sdk.add_parser("remove")
    remove.add_argument("name")
    remove.add_argument("--yes", required=True, action="store_true")
    export = sdk.add_parser("export")
    export.add_argument("name", nargs="?")
    export.add_argument("-o", "--output", type=Path)
    sdk.add_parser("import").add_argument("archive", type=Path)
    doctor = actions.add_parser("doctor", help="验证工具、SDK 及测试编译")
    doctor.add_argument("--host")
    doctor.add_argument("--require", nargs="+", default=[], help="检查指定 pkg-config 模块")
    project = actions.add_parser("build", help="编译 CMake 工程")
    project.add_argument("source", nargs="?", default=Path.cwd(), type=Path)
    project.add_argument("-j", "--jobs", type=int)
    project.add_argument("--debug", action="store_true", help="在独立的 -debug 目录生成调试版")
    project.add_argument("-D", dest="definitions", action="append", default=[])
    actions.add_parser("check", help="检查 ARM64 产物").add_argument("binary", type=Path)
    model = actions.add_parser("model", help="生成模型后处理库")
    model.add_subparsers(required=True).add_parser("prepare").add_argument("directory", type=Path)
    for action in ("deploy", "run"):
        remote = actions.add_parser(action, help="仅上传指定产物" if action == "deploy" else "显式启动板端程序")
        remote.add_argument("binary", nargs="?", type=Path if action == "deploy" else str,
                            help="默认部署当前工程的唯一发布版程序，或运行上次部署的程序")
        remote.add_argument("--host", help="user@host 或菜单中设置的默认板卡")
        remote.add_argument("--dir", help="板端目录，默认 edgeboard/build")
    return cli


def manage(args):
    op = args.operation
    if op == "list":
        active = store.home() / "active"
        current = active.read_text().strip() if active.exists() else ""
        for manifest in sorted((store.home() / "sdks").glob("*/manifest.json")):
            name = manifest.parent.name
            print("*" if name == current else "-", name)
    elif op == "create":
        print("已安装并启用", collect.install(args))
    elif op == "import":
        print("已安装并启用", store.install(lambda root: store.unpack(args.archive, root), build.probe))
    elif op == "repair":
        drivers.repair(store.selected(args.sdk), args.host, offline=args.from_dir)
    elif op == "export":
        root = store.selected(args.name or args.sdk)
        output = args.output or Path(f"edgeboard-sdk-{root.name}-linux-x86_64.tar.xz")
        store.export(root, output)
        print(output)
    elif op == "use":
        store.activate(store.selected(args.name))
    elif op == "remove":
        root = store.selected(args.name)
        active = store.home() / "active"
        if active.exists() and active.read_text().strip() == root.name:
            active.unlink()
        shutil.rmtree(root)


def doctor(args):
    if args.host:
        collect.diagnose(args.host)
        return
    for tool in ("cmake", "ninja", "pkg-config", "rsync", "ssh"):
        print(f"主机 {tool}: {shutil.which(tool) or '未安装'}")
    root = store.selected(args.sdk)
    meta = store.verify(root)
    print(json.dumps({k: v for k, v in meta.items() if k != "files"}, indent=2))
    collect.check_layout(root / "sysroot")
    for pkg in args.require:
        print(pkg, build.output(root, "pkg-config", "--print-errors", "--modversion", pkg))
    if "ppnc" in args.require:
        drivers.check_ppnc(root)
    build.probe(root)


def main(argv=None):
    if argv is None and len(sys.argv) == 1 and sys.stdin.isatty():
        argv = ["menu"]
    args = parser().parse_args(argv)
    try:
        if args.action == "menu":
            from .menu import show
            return show(args.sdk, args.choice)
        if args.action == "sdk":
            with collect.connection(getattr(args, "host", None)):
                return manage(args)
        if args.action == "doctor":
            return doctor(args)
        if args.action == "run":
            return workspace.run(args.host or workspace.board(), args.binary, args.dir)
        root = store.selected(args.sdk)
        if args.action == "build":
            source = args.source.resolve()
            dest = source / "build-arm64" / (root.name + ("-debug" if args.debug else ""))
            options = ["-D" + d for d in args.definitions]
            if args.debug:
                options.append("-DCMAKE_BUILD_TYPE=Debug")
            build.compile_project(root, source, dest, options, args.jobs)
        elif args.action == "check":
            build.inspect(root, args.binary)
        elif args.action == "model":
            operations.prepare(root, args.directory)
        elif args.action == "deploy":
            workspace.deploy(root, args.host or workspace.board(), args.binary, args.dir or "edgeboard/build")
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        print(f"edgeboard: {exc}", file=sys.stderr)
        return 1
