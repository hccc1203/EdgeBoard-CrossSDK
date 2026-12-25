import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from edgeboard import collect, drivers, store


REPORT = """aarch64
glibc 2.27
7.5.0
AP_VERSION_ID=W23.08.3
    linux-vdso.so.1 (0x0000ffff)
    libpaddlepi_encrypt.so => /usr/local/lib/decryption/libpaddlepi_encrypt.so (0x0000aaaa)
    libPVROCL.so => /usr/lib/libPVROCL.so (0x0000bbbb)
    libvendor.so.1 => /opt/gpu/libvendor.so.1 (0x0000cccc)
    /lib/ld-linux-aarch64.so.1 (0x0000dddd)
"""


class DriverTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.board = Path(temp) / "board"
        self.root = Path(temp) / "sdk"
        self.tree = self.root / "sysroot"
        (self.tree / "usr/lib").mkdir(parents=True)
        for file in (drivers.PPNC, "usr/local/lib/decryption/libpaddlepi_encrypt.so"):
            path = self.tree / file
            path.parent.mkdir(parents=True)
            path.touch()
        store.seal(self.root, {"name": "test", "firmware": "W23.08.3"})
        self.enterContext(patch("edgeboard.collect.remote", return_value=REPORT))
        for file in ("usr/lib/libPVROCL.so", "opt/gpu/libvendor.so.1"):
            path = self.board / file
            path.parent.mkdir(parents=True)
            path.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00")
        real_run = subprocess.run

        def local_rsync(cmd, **kwargs):
            return real_run([s.replace("board:", str(self.board)) for s in cmd], **kwargs)

        self.rsync = self.enterContext(patch("subprocess.run", side_effect=local_rsync))

    def test_repair_and_repeat(self):
        drivers.repair(self.root, "board")
        meta = store.verify(self.root)
        self.assertIn("sysroot/usr/lib/libPVROCL.so", meta["files"])
        self.assertIn("sysroot/usr/lib/libvendor.so.1", meta["files"])
        self.assertNotIn("sysroot/usr/lib/libpaddlepi_encrypt.so", meta["files"])
        drivers.repair(self.root, "board")
        self.rsync.assert_called_once()

    def test_offline_repair_no_network(self):
        offline = self.board / "export"
        offline.mkdir()
        (offline / "board.txt").write_text(REPORT)
        for path in ("usr/lib/libPVROCL.so", "opt/gpu/libvendor.so.1"):
            (offline / Path(path).name).write_bytes((self.board / path).read_bytes())
        with patch("edgeboard.collect.remote", side_effect=AssertionError("unexpected SSH")):
            drivers.repair(self.root, None, offline=offline)
        self.rsync.assert_not_called()
        store.verify(self.root)
        self.assertTrue((self.tree / "usr/lib/libPVROCL.so").is_file())

    def test_incomplete_offline_export_does_not_modify_sdk(self):
        (self.board / "board.txt").write_text(REPORT)
        with self.assertRaisesRegex(ValueError, "libPVROCL.so"):
            drivers.repair(self.root, None, offline=self.board)
        store.verify(self.root)

    def test_wrong_architecture_rolls_back(self):
        (self.board / "opt/gpu/libvendor.so.1").write_bytes(b"invalid")
        with self.assertRaisesRegex(ValueError, "ARM64"):
            drivers.repair(self.root, "board")
        store.verify(self.root)
        self.assertFalse((self.tree / "usr/lib/libPVROCL.so").exists())

    def test_wrong_firmware(self):
        with patch("edgeboard.collect.remote", return_value=REPORT.replace("W23", "W22")):
            with self.assertRaisesRegex(ValueError, "firmware"):
                drivers.repair(self.root, "board")
        self.rsync.assert_not_called()

    def test_board_missing_driver(self):
        with self.assertRaisesRegex(ValueError, "libPVROCL"):
            drivers.missing(self.tree, ["libPVROCL.so => not found"])

    def test_doctor_checks_indirect_dependencies_before_and_after_repair(self):
        report = " 0x0001 (NEEDED) Shared library: [libPVROCL.so]"
        with patch("edgeboard.build.output", return_value=report):
            with self.assertRaisesRegex(ValueError, "libPVROCL.so.*sdk repair"):
                drivers.check_ppnc(self.root)
            drivers.repair(self.root, "board")
            drivers.check_ppnc(self.root)


class ConnectionTest(unittest.TestCase):
    def test_ssh_failure_does_not_dump_remote_script(self):
        with patch("edgeboard.collect.subprocess.run") as run:
            run.return_value.returncode = 255
            with self.assertRaisesRegex(ValueError, "SSH.*board") as error:
                collect.remote("board", collect.BOARD_PROBE)
            self.assertNotIn("uname", str(error.exception))

    def test_ssh_connection_lifetime(self):
        with collect.connection("board"):
            with patch("edgeboard.collect.subprocess.run") as run:
                run.return_value.returncode = 0
                collect.remote("board", "uname -m")
                args = run.call_args.args[0]
                socket = args[args.index("-S") + 1]
                self.assertIn(socket, collect.rsync_shell()[1])
                self.assertEqual(Path(socket).parent.stat().st_mode & 0o777, 0o700)
        self.assertFalse(Path(socket).parent.exists())
        self.assertFalse(collect.rsync_shell())
