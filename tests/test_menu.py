from contextlib import chdir, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from edgeboard import build, cli, menu, store, toolchain, workspace


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, EDGEBOARD_HOME=str(self.tmp / "state")))
        self.enterContext(chdir(self.tmp))
        self.enterContext(redirect_stdout(StringIO()))

    def test_install_launches_menu_and_quits(self):
        runner = build.PROJECT / "install.sh"
        env = dict(os.environ, EDGEBOARD_BIN_DIR=str(self.tmp / "bin"))
        result = subprocess.run([runner], input="0\n", text=True, capture_output=True, check=True, env=env)
        self.assertEqual((self.tmp / "bin/edgeboard").resolve(), build.PROJECT / "bin/edgeboard")
        self.assertIn("从零配置交叉编译环境", result.stdout)
        self.assertIn("管理板卡连接", result.stdout)
        direct = subprocess.run([runner, "1"], input="0\n0\n", text=True,
                                capture_output=True, check=True, env=env)
        self.assertLess(direct.stdout.index("输入 0 可返回主菜单"), direct.stdout.index("请输入选项"))
        result = subprocess.run([runner, "--no-menu"], text=True, capture_output=True, check=True, env=env)
        self.assertNotIn("请输入选项", result.stdout)

    def test_new_project_and_remembered_board(self):
        choices = ["x", "6", "1", "192.168.31.200", "5", "Test Car", "0"]
        with patch("builtins.input", side_effect=choices):
            self.assertEqual(cli.main(["menu"]), 0)
        self.assertEqual(workspace.board(), "edgeboard@192.168.31.200")
        self.assertEqual(json.loads((store.home() / "workspace.json").read_text()),
                         {"board": "edgeboard@192.168.31.200"})
        dest = self.tmp / "Test Car"
        self.assertEqual({p.name for p in dest.iterdir()},
                         {"CMakeLists.txt", "main.cpp", "lane.h", ".gitignore", "LICENSE", "THIRD_PARTY_NOTICES.md"})
        (dest / "main.cpp").write_text("modified")
        with self.assertRaises(ValueError):
            workspace.new_project(dest)
        self.assertEqual((dest / "main.cpp").read_text(), "modified")

    def test_cancel_or_eof(self):
        with patch("builtins.input", side_effect=["2", "0", "6", "0", "5", EOFError()]):
            self.assertEqual(cli.main(["menu"]), 0)
        self.assertFalse(store.home().exists())

    def test_toolchain_mismatch_is_not_cached(self):
        for payload, reason in [(b"<HTML>redirect", "网页"), (b"short", "大小不符"),
                                (b"incorrect archive", "SHA-256")]:
            with self.subTest(reason=reason), patch.object(toolchain, "SIZE", 17), \
                    patch("urllib.request.urlopen", side_effect=lambda *a, **kw: BytesIO(payload)), \
                    redirect_stdout(StringIO()) as log:
                with self.assertRaisesRegex(ValueError, "所有下载源"):
                    toolchain.download()
                self.assertIn(reason, log.getvalue())
                self.assertFalse((store.home() / "downloads" / toolchain.ARCHIVE).exists())

    def test_download_source_priority_and_verified_fallback(self):
        for first in (b"abc", b"<html>", b"bad", TimeoutError("timeout")):
            responses = [first if isinstance(first, Exception) else BytesIO(first), BytesIO(b"abc")]
            with self.subTest(first=first), patch.object(toolchain, "SIZE", 3), \
                    patch.object(toolchain, "SHA256", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"), \
                    patch("urllib.request.urlopen", side_effect=responses) as fetch:
                archive = toolchain.download()
                self.assertEqual(archive.read_bytes(), b"abc")
                expected = [toolchain.MIRROR]
                if first != b"abc":
                    expected.append(toolchain.ARM)
                self.assertEqual([call.args[0] for call in fetch.call_args_list], expected)
                archive.unlink()

    def test_manual_download_directory_retry(self):
        archive = self.tmp / toolchain.ARCHIVE
        archive.write_bytes(b"abc")
        with patch.object(toolchain, "local", return_value=None), \
                patch.object(toolchain, "download", side_effect=ValueError("网页")), \
                patch.object(toolchain, "SIZE", 3), \
                patch.object(toolchain, "SHA256", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"), \
                patch("builtins.input", side_effect=["y", "missing", str(self.tmp)]):
            self.assertEqual(menu.select_tools(), archive)

    def test_bootstrap_uses_board_and_local_toolchain(self):
        def populate(folder, args):
            self.assertEqual(args.host, "edgeboard@10.0.0.2")
            self.assertEqual(args.toolchain, self.tmp / "toolchain")
            store.seal(folder, {"name": args.name})

        info = {"firmware": "W23.08.3", "libc": "glibc 2.27", "gcc": "7.5.0"}
        with patch("builtins.input", side_effect=["10.0.0.2", ""]), \
                patch.object(menu, "ensure_tools"), \
                patch.object(toolchain, "local", return_value=self.tmp / "toolchain"), \
                patch("edgeboard.collect.board_info", return_value=info), \
                patch("edgeboard.collect.create", side_effect=populate), patch.object(build, "probe"):
            menu.setup()
        self.assertEqual(store.selected().name, "w23.08.3")
        self.assertEqual(workspace.board(), "edgeboard@10.0.0.2")

    def test_shortcuts_use_only_successful_deployments(self):
        (self.tmp / "CMakeLists.txt").touch()
        sdk = store.home() / "sdks/board"
        sdk.mkdir(parents=True)
        store.seal(sdk, {"name": "board"})
        store.activate(sdk)
        workspace.set_board("user@board")
        dest = self.tmp / "build-arm64/board"
        dest.mkdir(parents=True)
        for name in ("smartcar", "extra", "libabc.so"):
            path = dest / name
            path.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\x00")
            path.chmod(0o755)
        with patch("edgeboard.operations.deploy") as deploy, \
                patch("edgeboard.operations.run") as run, patch("sys.stderr", new=StringIO()):
            self.assertEqual(cli.main(["deploy"]), 1)
            deploy.assert_not_called()
            (dest / "extra").unlink()
            deploy.side_effect = OSError("unreachable")
            self.assertEqual(cli.main(["deploy"]), 1)
            self.assertEqual(cli.main(["run"]), 1)
            deploy.side_effect = None
            cli.main(["deploy"])
            deploy.assert_called_with(sdk, "user@board", dest / "smartcar", "edgeboard/build")
            run.assert_not_called()
            cli.main(["run"])
            run.assert_called_once_with("user@board", "edgeboard/build", "smartcar")
            workspace.set_board("other")
            self.assertEqual(cli.main(["run"]), 1)
            self.assertEqual(run.call_count, 1)
            cli.main(["run", "hello", "--host", "demo", "--dir", "test"])
            run.assert_called_with("demo", "test", "hello")
