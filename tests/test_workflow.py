import io
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from edgeboard import build, collect, operations, store


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.enterContext(patch.dict(os.environ, EDGEBOARD_HOME=str(self.base / "user")))

    def test_rsync_snapshot(self):
        source = self.base / "source with spaces"
        dest = self.base / "sysroot"
        dest.mkdir()
        lib = source / "usr/local/lib"
        lib.mkdir(parents=True)
        (lib / "libfoo.so.1").write_bytes(b"foo")
        (lib / "libfoo.so").symlink_to("/usr/local/lib/libfoo.so.1")
        (source / "home").mkdir()
        (source / "home/secret").write_text("private")
        (source / "opt/vendor").mkdir(parents=True)
        (source / "opt/vendor/include.h").touch()
        collect.sync(dest, None, source, ["/opt/vendor"])
        self.assertEqual((dest / "usr/local/lib/libfoo.so").read_bytes(), b"foo")
        self.assertTrue((dest / "opt/vendor/include.h").is_file())
        self.assertFalse((dest / "home").exists())

    def test_rollback_and_duplicate(self):
        def seal_named(key):
            return lambda root: store.seal(root, {"name": key})
        store.install(seal_named("one"), lambda root: None)
        with self.assertRaises(ValueError):
            store.install(seal_named("one"), lambda root: None)
        def failed_probe(root):
            raise ValueError("wrong compiler")
        with self.assertRaisesRegex(ValueError, "wrong compiler"):
            store.install(seal_named("other"), failed_probe)
        self.assertEqual(store.selected().name, "one")
        self.assertEqual(list((store.home() / "sdks").iterdir()), [store.selected()])

    def test_bad_archives(self):
        for entries in (["../x"], ["/abs"], ["x", "x"], ["s", "s/x"]):
            archive = self.base / "sdk.tar"
            with tarfile.open(archive, "w") as tf:
                for entry in entries:
                    item = tarfile.TarInfo(entry)
                    if entry == "s":
                        item.type = tarfile.SYMTYPE
                        item.linkname = ".."
                    tf.addfile(item)
            with tempfile.TemporaryDirectory(dir=self.base) as dest:
                with self.assertRaises((ValueError, OSError)):
                    store.unpack(archive, Path(dest))
            self.assertFalse((self.base / "x").exists())

    def test_bad_nms_keeps_library(self):
        old = self.base / "nms.tar.so"
        old.write_bytes(b"existing")
        with tarfile.open(self.base / "nms.tar", "w") as archive:
            item = tarfile.TarInfo("lib0.o")
            item.size = 3
            archive.addfile(item, io.BytesIO(b"x86"))
        with self.assertRaisesRegex(ValueError, "ARM64"):
            operations.prepare(self.base, self.base)
        self.assertEqual(old.read_bytes(), b"existing")

    def test_toolchain_archive_and_hard_links(self):
        source = self.base / "toolchain-source"
        source.mkdir()
        compiler = source / "aarch64-linux-gnu-g++"
        compiler.write_text("test payload")
        compiler.chmod(0o755)
        archive = self.base / "tools.tar"
        with tarfile.open(archive, "w") as tf:
            tf.add(source, "gcc/bin")
        root = self.base / "sdk"
        root.mkdir()
        collect.copy_toolchain(archive, root)
        installed = root / "toolchain/bin/aarch64-linux-gnu-g++"
        (installed.parent / "alias").hardlink_to(installed)
        store.seal(root, {"name": "test"})
        pack = self.base / "sdk.tar.xz"
        store.export(root, pack)
        dest = self.base / "imported"
        dest.mkdir()
        store.unpack(pack, dest)
        self.assertTrue(os.access(dest / "toolchain/bin/alias", os.X_OK))

    def test_clean_environment(self):
        with patch.dict(os.environ, PKG_CONFIG_PATH="/host", CPATH="/host", CXX="g++"):
            env = build.environment(self.base)
        self.assertNotIn("CPATH", env)
        self.assertNotIn("CXX", env)
        self.assertFalse(env["PKG_CONFIG_PATH"])
        for entry in env["PKG_CONFIG_LIBDIR"].split(":"):
            self.assertTrue(Path(entry).is_relative_to(self.base / "sysroot"))

    def test_cli(self):
        cli = Path(__file__).resolve().parents[1] / "bin/edgeboard"
        for key in ("a", "b"):
            store.install(lambda p: store.seal(p, {"name": key}), lambda p: None)
        subprocess.run([cli, "sdk", "use", "a"], check=True)
        self.assertEqual(store.selected().name, "a")
        result = subprocess.check_output([cli, "sdk", "list"], text=True)
        self.assertIn("* a", result)
        self.assertIn("- b", result)

    def test_reject_shell_fragments(self):
        for value in ("-oProxyCommand=...", "board;id", "name@a b", "$(id)"):
            with self.assertRaises(ValueError):
                collect.host(value)
        for value in ("../../etc", "a;ls", "-rf", "a\nb"):
            with self.assertRaises(ValueError):
                operations.remote_path(value)

    def test_readelf_symbol_providers(self):
        # Use the host readelf to exercise its actual version-section format.
        reader = self.base / "toolchain/bin/aarch64-linux-gnu-readelf"
        reader.parent.mkdir(parents=True)
        reader.symlink_to("/usr/bin/readelf")
        loader = self.base / "sysroot/lib64"
        loader.mkdir(parents=True)
        (loader / "ld-linux-x86-64.so.2").symlink_to("/lib64/ld-linux-x86-64.so.2")
        libc = self.base / "sysroot/lib/libc.so.6"
        libc.parent.mkdir()
        libc.symlink_to("/lib/x86_64-linux-gnu/libc.so.6")
        with patch.object(build, "arm64"):
            build.inspect(self.base, Path("/usr/bin/true"))
            libc.unlink()
            libc.symlink_to("/usr/bin/true")
            with self.assertRaisesRegex(ValueError, "GLIBC"):
                build.inspect(self.base, Path("/usr/bin/true"))
