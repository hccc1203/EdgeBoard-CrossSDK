import os
from pathlib import Path
import tempfile
import unittest

from edgeboard import store, build


class SDKTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.sdk = self.base / "board"
        self.lib = self.sdk / "sysroot/lib"
        self.lib.mkdir(parents=True)
        (self.lib / "real").write_bytes(b"content")
        (self.lib / "alias").symlink_to("/lib/real")
        self.pack = self.base / "board.tar.xz"

    def test_roundtrip(self):
        store.relocate(self.sdk / "sysroot")
        store.seal(self.sdk, {"name": "board"})
        store.export(self.sdk, self.pack)
        dest = self.base / "other"
        dest.mkdir()
        store.unpack(self.pack, dest)
        self.assertEqual((dest / "sysroot/lib/alias").read_bytes(), b"content")
        self.assertFalse(os.path.isabs(os.readlink(dest / "sysroot/lib/alias")))
        (dest / "sysroot/lib/real").write_text("corrupt")
        with self.assertRaises(ValueError):
            store.verify(dest)

    def test_escape(self):
        (self.lib / "bad").symlink_to("../../../outside")
        with self.assertRaises(ValueError):
            store.relocate(self.sdk / "sysroot")

    def test_gzip_roundtrip(self):
        store.relocate(self.sdk / "sysroot")
        store.seal(self.sdk, {"name": "board"})
        archive = self.base / "board.tar.gz"
        store.export(self.sdk, archive)
        self.assertEqual(archive.read_bytes()[:2], b"\x1f\x8b")
        dest = self.base / "fresh"
        dest.mkdir()
        store.unpack(archive, dest)
        self.assertEqual((dest / "sysroot/lib/alias").read_bytes(), b"content")

    def test_bad_name(self):
        for name in ("../outside", ".", "", "-x", "/abs", "a/b"):
            with self.assertRaises(ValueError):
                store.name(name)

    def test_host_binary(self):
        with self.assertRaises(ValueError):
            build.arm64(Path("/bin/sh"))

    def test_abi(self):
        with self.assertRaisesRegex(ValueError, "GLIBC_2.34"):
            build.require_versions({"GLIBC_2.34"}, {"GLIBC_2.27"})
