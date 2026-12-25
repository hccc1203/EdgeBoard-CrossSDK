"""Exercise the search layout reported by a W23.08.3 competition board."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from edgeboard import build, collect


VENDORS = {"ppnc": "ppnc_runtime", "onnx": "onnxruntime", "libserial": "serial"}


class BoardTest(unittest.TestCase):
    def test_single_diagnostic_session(self):
        text = ("aarch64\nglibc 2.27\n7.5.0\nAP_VERSION_ID=W23.08.3\n"
                "opencv 3.4.8\nopencv4: no .pc\n/usr/bin/rsync\n")
        report = io.StringIO()
        with patch.object(collect, "remote", return_value=text) as ssh, redirect_stdout(report):
            collect.diagnose("edgeboard@board")
        ssh.assert_called_once()
        self.assertIn("W23.08.3", report.getvalue())
        self.assertIn("opencv 3.4.8", report.getvalue())

    def test_nested_elf_deps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = ""
            for vendor, lib in VENDORS.items():
                path = root / "sysroot/usr/local/lib" / vendor / f"lib{lib}.so.1"
                path.parent.mkdir(parents=True)
                path.touch()
                report += f" (NEEDED) Shared library: [{path.name}]\n"
            with patch.object(build, "output", return_value=report), patch.object(build, "arm64"):
                build.inspect(root, root / "icar")
                path.unlink()
                with self.assertRaisesRegex(ValueError, "libserial"):
                    build.inspect(root, root / "icar")

    @unittest.skipUnless(shutil.which("cmake") and shutil.which("pkg-config"), "requires CMake and pkg-config")
    def test_cmake_vendor_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(build.PROJECT / "cmake", root / "cmake")
            (root / "host/bin").mkdir(parents=True)
            (root / "host/bin/pkg-config").symlink_to(shutil.which("pkg-config"))
            prefix = root / "sysroot/usr/local"
            cv = prefix / "share/OpenCV"
            cv.mkdir(parents=True)
            (cv / "OpenCVConfig.cmake").write_text('set(OpenCV_VERSION "3.4.8")\n')
            pc = prefix / "lib/pkgconfig"
            pc.mkdir(parents=True)
            for pkg, lib in dict(VENDORS, **{"glib-2.0": "glib-2.0"}).items():
                libdir = prefix / "lib" / pkg
                libdir.mkdir()
                (libdir / f"lib{lib}.so").touch()
                (prefix / "include" / pkg).mkdir(parents=True)
                (pc / f"{pkg}.pc").write_text(
                    f"Name: {pkg}\nDescription: board fixture\nVersion: 1\n"
                    f"Cflags: -I/usr/local/include/{pkg}\nLibs: -L/usr/local/lib/{pkg} -l{lib}\n")
            (root / "CMakeLists.txt").write_text("""
cmake_minimum_required(VERSION 3.16)
project(check NONE)
find_package(EdgeBoard CONFIG REQUIRED COMPONENTS OpenCV Serial ONNX PPNC)
file(WRITE "${CMAKE_BINARY_DIR}/paths.txt"
    "${OpenCV_VERSION} ${CMAKE_EXE_LINKER_FLAGS_INIT} ${EB_Serial_LINK_LIBRARIES} ${EB_ONNX_LINK_LIBRARIES} ${EB_PPNC_LINK_LIBRARIES}")
""")
            subprocess.run(["cmake", "-S", root, "-B", root / "out",
                            f"-DCMAKE_TOOLCHAIN_FILE={root}/cmake/edgeboard-toolchain.cmake"],
                           env=build.environment(root), check=True, stdout=subprocess.DEVNULL)
            paths = (root / "out/paths.txt").read_text()
            self.assertIn("3.4.8", paths)
            for vendor, lib in VENDORS.items():
                path = prefix / "lib" / vendor
                self.assertIn(f'-rpath-link,"{path}"', paths)
                self.assertIn(str(path / f"lib{lib}.so"), paths)
