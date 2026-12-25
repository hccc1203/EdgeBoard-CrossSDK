"""Build and inspect target executables without running them on the host."""
import os
from pathlib import Path
import re
import subprocess
import tempfile


TRIPLE = "aarch64-linux-gnu"
PROJECT = Path(__file__).resolve().parents[1]
LIBDIRS = (PROJECT / "cmake/library-dirs.txt").read_text().splitlines()


def arm64(path):
    with path.open("rb") as f:
        header = f.read(20)
    if len(header) != 20 or header[:6] != b"\x7fELF\x02\x01" or header[18:20] != b"\xb7\x00":
        raise ValueError(f"需要 ARM64 小端 ELF: {path}")


def require_versions(required, available):
    missing = required - available
    if missing:
        raise ValueError("板端缺少符号版本: " + ", ".join(sorted(missing)))


def environment(root):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("PKG_CONFIG", "CMAKE_", "CCACHE_")) or key in {
                "CC", "CXX", "CFLAGS", "CPPFLAGS", "CXXFLAGS", "LDFLAGS",
                "CPATH", "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "LIBRARY_PATH",
                "GCC_EXEC_PREFIX", "COMPILER_PATH", "LD_PRELOAD"}:
            del env[key]
    sysroot = root / "sysroot"
    dirs = [sysroot / d / "pkgconfig" for d in (*LIBDIRS, "usr/share", "usr/local/share")]
    env.update(PATH=f"{root}/host/bin:{root}/toolchain/bin:/usr/bin:/bin",
               LD_LIBRARY_PATH=str(root / "host/lib"), LC_ALL="C",
               PKG_CONFIG_LIBDIR=os.pathsep.join(map(str, dirs)),
               PKG_CONFIG_SYSROOT_DIR=str(sysroot), PKG_CONFIG_PATH="")
    return env


def output(root, *cmd):
    return subprocess.check_output(cmd, env=environment(root), text=True).strip()


def inspect(root, binary):
    arm64(binary)
    reader = root / "toolchain/bin/aarch64-linux-gnu-readelf"
    report = output(root, reader, "-W", "-d", "-V", "-l", binary)
    target = root / "sysroot"
    loader = re.search(r"Requesting program interpreter: (.+?)\]", report)
    if loader:
        path = loader[1]
        if not path.startswith("/") or ".." in Path(path).parts:
            raise ValueError(f"无效动态加载器路径 {path}")
        arm64(target / path.lstrip("/"))
    for paths in re.findall(r"\((?:RUNPATH|RPATH)\).*?\[(.*?)\]", report):
        if str(root) in paths or "/build-arm64/" in paths:
            raise ValueError(f"运行路径包含主机目录: {paths}")
    for lib in re.findall(r"\(NEEDED\).*?\[(.*?)\]", report):
        if Path(lib).name != lib:
            raise ValueError(f"依赖含路径: {lib}")
        found = next((target / d / lib for d in LIBDIRS if (target / d / lib).is_file()), None)
        if not found:
            raise ValueError(f"sysroot 缺少 {lib}，请检查采集范围")
        arm64(found)
        if lib in ("libc.so.6", "libstdc++.so.6", "libgcc_s.so.1", "libm.so.6", "libpthread.so.0"):
            needed = report.split("Version needs section")[-1].split("File: " + lib + " ")
            if len(needed) > 1:
                pattern = r"Name: ((?:GLIBCXX|GLIBC|CXXABI|GCC)_[\d.]+)"
                required = set(re.findall(pattern, needed[1].split("File: ")[0]))
                definitions = output(root, reader, "-W", "-V", found).split("Version needs section")[0]
                require_versions(required, set(re.findall(pattern, definitions)))
    print(f"ARM64 与直接依赖检查通过: {binary}")


def compile_project(root, source, dest, args=(), jobs=None):
    env = environment(root)
    cmake = root / "host/bin/cmake"
    if not (source / "CMakeLists.txt").exists():
        raise ValueError(f"{source} 中没有 CMakeLists.txt")
    if jobs is not None and jobs < 1:
        raise ValueError("-j 需要正整数")
    if any(arg.split("=", 1)[0].split(":", 1)[0] in {
            "-DCMAKE_TOOLCHAIN_FILE", "-DCMAKE_C_COMPILER", "-DCMAKE_CXX_COMPILER",
            "-DCMAKE_SYSROOT"} for arg in args):
        raise ValueError("SDK 已指定目标工具链、编译器及 sysroot")
    cmd = [cmake, "-S", source, "-B", dest, "-G", "Ninja",
           "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
           *args, f"-DCMAKE_TOOLCHAIN_FILE={root}/cmake/edgeboard-toolchain.cmake"]
    subprocess.run(cmd, check=True, env=env)
    # Both pkg-config and imported targets occur in existing EdgeBoard projects.
    # Avoid requiring the board's GPU libraries for non-PPNC examples.
    from . import drivers
    if (root / "sysroot" / drivers.PPNC).is_file():
        with (dest / "build.ninja").open(errors="replace") as ninja:
            if any(line.lstrip().startswith("LINK_LIBRARIES =") and
                   re.search(r"(?:-lppnc_runtime\b|/libppnc_runtime\.so\b)", line) for line in ninja):
                drivers.check_ppnc(root)
    cache = (dest / "CMakeCache.txt").read_text()
    for lang in ("C", "CXX"):
        match = re.search(rf"^CMAKE_{lang}_COMPILER:[^=]+=(.+)$", cache, re.M)
        if match and not Path(match[1]).is_relative_to(root / "toolchain"):
            raise ValueError(f"缓存中的编译器不属于当前 SDK，请更换构建目录: {match[1]}")
    cmd = [cmake, "--build", dest, "--parallel"]
    if jobs:
        cmd.append(str(jobs))
    subprocess.run(cmd, check=True, env=env)
    for path in dest.rglob("*"):
        if ("CMakeFiles" in path.parts or path.is_symlink() or not path.is_file()
                or not os.access(path, os.X_OK)):
            continue
        with path.open("rb") as f:
            if f.read(4) == b"\x7fELF":
                inspect(root, path)


def probe(root):
    if output(root, root / "toolchain/bin/aarch64-linux-gnu-g++", "-dumpmachine") != TRIPLE:
        raise ValueError("交叉工具链目标错误")
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "build"
        compile_project(root, PROJECT / "examples/hello", dest)
        arm64(dest / "hello")
