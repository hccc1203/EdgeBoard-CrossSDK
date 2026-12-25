"""Create one relocatable SDK from a development board or a local mirror."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile

from . import build, store


# /./ anchors relative paths for rsync -R. Don't collect home, SSH keys or models.
PATHS = ("lib/aarch64-linux-gnu", "lib/ld-linux-aarch64.so.1",
         "usr/include", "usr/lib/aarch64-linux-gnu", "usr/lib/gcc/aarch64-linux-gnu",
         "usr/lib/pkgconfig", "usr/share/pkgconfig", "usr/share/cmake",
         "usr/local/include", "usr/local/lib", "usr/local/share/OpenCV",
         "usr/local/share/opencv4", "usr/local/share/pkgconfig", "etc/os-release")


def host(value):
    if not re.fullmatch(r"(?:[a-zA-Z0-9_][\w.-]*@)?[a-zA-Z0-9][a-zA-Z0-9.-]*", value):
        raise ValueError("请使用 user@host 或 SSH 配置中的主机别名")
    return value


_control = ContextVar("ssh_options", default=())


@contextmanager
def connection(machine):
    """Reuse one authenticated connection within a CLI operation only."""
    if not machine:
        yield
        return
    with tempfile.TemporaryDirectory(prefix="eb-", dir="/tmp") as folder:
        socket = str(Path(folder) / "ssh")
        token = _control.set(("-S", socket, "-o", "ControlMaster=auto", "-o", "ControlPersist=120"))
        try:
            yield
        finally:
            _control.reset(token)
            if Path(socket).is_socket():
                subprocess.run(["ssh", "-S", socket, "-O", "exit", host(machine)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def rsync_shell():
    return ["-e", shlex.join(["ssh", *_control.get()])] if _control.get() else []


def remote(machine, command, capture=True):
    result = subprocess.run(["ssh", *_control.get(), "-o", "ConnectTimeout=8", host(machine), command],
                            text=True, stdout=subprocess.PIPE if capture else None)
    if result.returncode == 255:
        raise ValueError(f"SSH 连接 {machine} 失败，详情见上方。请核对板卡 IP、网络和登录信息。"
                         "如 WSL 无法访问板卡，可用 sdk repair --from-dir 离线补采。")
    if result.returncode != 0:
        raise ValueError(f"{machine} 上的命令执行失败，退出码 {result.returncode}")
    return result.stdout.strip() if capture else None


BOARD_PROBE = r"""set -e
uname -m
getconf GNU_LIBC_VERSION
if command -v g++ >/dev/null; then g++ -dumpfullversion; else echo unknown; fi
grep '^AP_VERSION_ID=' /etc/os-release || echo AP_VERSION_ID=unknown
"""


def parse_board_info(data):
    if len(data) != 4 or data[0] != "aarch64":
        raise ValueError(f"板端架构或探测输出异常: {data}")
    return {"arch": data[0], "libc": data[1], "gcc": data[2],
            "firmware": data[3].split("=", 1)[-1].strip('"')}


def board_info(machine):
    return parse_board_info(remote(machine, BOARD_PROBE).splitlines())


def diagnose(machine):
    lines = remote(machine, BOARD_PROBE + r"""set +e
for p in glib-2.0 libserial ppnc onnx opencv opencv4; do
    if pkg-config --exists "$p"; then
        echo "$p $(pkg-config --modversion "$p")"
        pkg-config --cflags --libs "$p"
    else
        echo "$p: no .pc"
    fi
done
command -v rsync || echo "rsync: missing"
find /usr/local /usr/lib /opt -name OpenCVConfig.cmake 2>/dev/null || true
""").splitlines()
    print(parse_board_info(lines[:4]))
    print(*lines[4:], sep="\n")


def sync(target, machine, snapshot, extra):
    if bool(machine) == bool(snapshot):
        raise ValueError("请选择 SSH 主机或本地快照")
    prefix = host(machine) + ":" if machine else str(snapshot.resolve())
    paths = list(PATHS)
    for path in extra:
        if not re.fullmatch(r"/(?:opt|usr/local)/[\w./+-]+", path) or ".." in Path(path).parts:
            raise ValueError(f"附加路径必须在 /opt 或 /usr/local 下: {path}")
        paths.append(path.lstrip("/"))
    cmd = ["rsync", *rsync_shell(), "-rlptR", "--chmod=Du+rwx,Fu+rw", "--ignore-missing-args",
           "--exclude=*.pyc", "--exclude=__pycache__", "--exclude=python*/",
           "--exclude=*.key", "--exclude=*.pem", "--exclude=*.onnx", "--exclude=.git/"]
    # os-release is often an absolute symlink; retain its standard backing file.
    paths.append("usr/lib/os-release")
    subprocess.run([*cmd, "--", *(f"{prefix}/./{p}" for p in paths), f"{target}/"], check=True)
    store.relocate(target)


def bundle_host(root):
    dest = root / "host"
    (dest / "bin").mkdir(parents=True)
    (dest / "lib").mkdir()
    for exe in ("cmake", "ninja", "pkg-config"):
        source = Path("/usr/bin") / exe
        if not source.is_file():
            raise ValueError(f"缺少 {source}，请运行 ./install.sh --deps")
        shutil.copy2(source, dest / "bin" / exe)
        # Only inspect locally installed Ubuntu binaries. Never run ldd on target files.
        out = subprocess.check_output(["ldd", source], text=True, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
        for soname, path in re.findall(r"(\S+) => (/\S+) ", out):
            if not re.fullmatch(r"lib(c|m|dl|pthread|rt|resolv|util|anl)\.so\.\d+", soname):
                shutil.copy2(path, dest / "lib" / soname)
    version = subprocess.check_output(["/usr/bin/cmake", "--version"], text=True)
    major_minor = re.search(r"cmake version (\d+\.\d+)", version)[1]
    share = f"share/cmake-{major_minor}"
    shutil.copytree(Path("/usr") / share, dest / share)


def check_layout(sysroot):
    for item in ("usr/include/stdio.h", "usr/lib/aarch64-linux-gnu/crt1.o",
                 "usr/lib/aarch64-linux-gnu/libc.so", "lib/aarch64-linux-gnu/libc.so.6",
                 "usr/lib/aarch64-linux-gnu/libstdc++.so.6", "lib/ld-linux-aarch64.so.1"):
        path = sysroot / item
        if not path.is_file():
            raise ValueError(f"板端开发文件缺失: /{item}")
        if item.endswith((".o", ".so.6", ".so.1")):
            build.arm64(path)


def copy_toolchain(tools, root):
    if tools.is_file():
        with tempfile.TemporaryDirectory(dir=root.parent) as temp:
            with tarfile.open(tools, "r:*") as archive:
                archive.extractall(temp, filter="data")
            bins = list(Path(temp).glob("*/bin/aarch64-linux-gnu-g++"))
            if len(bins) != 1:
                raise ValueError("工具链包内应含一个顶层目录和 bin/aarch64-linux-gnu-g++")
            bins[0].parents[1].rename(root / "toolchain")
    else:
        if (tools in (Path("/usr"), Path("/usr/local"), Path("/"))
                or root.is_relative_to(tools) or not (tools / "bin/aarch64-linux-gnu-g++").is_file()):
            raise ValueError("请通过 --toolchain 指定独立的 ARM64 工具链目录或官方压缩包，见 README")
        shutil.copytree(tools, root / "toolchain", symlinks=True)
    for p in (root / "toolchain").rglob("*"):
        store.check_link(p, root / "toolchain")


def create(root, args):
    if platform.machine() != "x86_64":
        raise ValueError("当前仅支持 x86_64 Linux 主机")
    tools = args.toolchain.expanduser().resolve()
    copy_toolchain(tools, root)
    for dep in ("cmake", "ninja", "pkg-config", "rsync"):
        if not (Path("/usr/bin") / dep).is_file():
            raise ValueError(f"缺少 {dep}，请运行 ./install.sh --deps")
    info = board_info(args.host) if args.host else {"arch": "aarch64", "firmware": "local"}
    sysroot = root / "sysroot"
    sysroot.mkdir()
    sync(sysroot, args.host, args.sysroot, args.include)
    check_layout(sysroot)
    shutil.copytree(build.PROJECT / "cmake", root / "cmake")
    bundle_host(root)
    if args.host:
        from . import drivers
        drivers.supplement(root, args.host, info)
    info["compiler"] = build.output(root, "aarch64-linux-gnu-g++", "-dumpfullversion")
    info["host"] = "x86_64-linux"
    components = {}
    for pkg in ("ppnc", "onnx", "libserial", "glib-2.0", "opencv", "opencv4"):
        result = subprocess.run(["pkg-config", "--modversion", pkg], text=True,
                                env=build.environment(root), capture_output=True)
        if not result.returncode:
            components[pkg] = result.stdout.strip()
    store.seal(root, dict(info, name=args.name, packages=components))
