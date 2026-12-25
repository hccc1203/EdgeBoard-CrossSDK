"""Linux integration test using Ubuntu cross packages, without vendor binaries."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from edgeboard import build, collect


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        sysroot = root / "sysroot"
        # Reuse the distro toolchain at its installed location for this test only.
        (root / "toolchain").symlink_to("/usr")
        shutil.copytree(PROJECT / "cmake", root / "cmake")
        collect.bundle_host(root)
        (sysroot / "usr").mkdir(parents=True)
        (sysroot / "lib").mkdir()
        distro = Path("/usr/aarch64-linux-gnu")
        (sysroot / "usr/aarch64-linux-gnu").symlink_to(distro)
        (sysroot / "lib/aarch64-linux-gnu").symlink_to(distro / "lib")
        (sysroot / "lib/ld-linux-aarch64.so.1").symlink_to(distro / "lib/ld-linux-aarch64.so.1")
        output = root / "out"
        build.compile_project(root, PROJECT / "examples/hello", output)
        binary = output / "hello"
        build.arm64(binary)
        hello = subprocess.check_output(["qemu-aarch64", "-L", distro, binary], text=True)
        if hello.strip() != "Hello, EdgeBoard!":
            raise RuntimeError(hello)
        print(hello.strip())
        car_out = root / "car"
        build.compile_project(root, PROJECT / "templates/smartcar", car_out)
        result = subprocess.check_output(["qemu-aarch64", "-L", distro, car_out / "smartcar"], text=True)
        if result.splitlines()[:3] != ["offset_px=-40", "offset_px=0", "offset_px=40"]:
            raise RuntimeError(result)
        print(result.strip())


if __name__ == "__main__":
    main()
