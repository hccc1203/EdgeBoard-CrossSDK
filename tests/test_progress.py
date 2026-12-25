from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

from edgeboard import progress


class ProgressTests(unittest.TestCase):
    def test_heartbeat_before_blocking_operation_finishes(self):
        visible = threading.Event()

        class Output(StringIO):
            def flush(self):
                if "已用" in self.getvalue():
                    visible.set()
                super().flush()

        with redirect_stdout(Output()) as output:
            with progress.stage("采集", waiting="等待响应", interval=0.01) as update:
                self.assertTrue(visible.wait(timeout=2))
                self.assertIn("等待响应", output.getvalue())
                update("已扫描 40 项")
        self.assertIn("完成", output.getvalue())
        self.assertIn("已扫描 40 项", output.getvalue())

    def test_rsync_progress_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "fake-rsync"
            script.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "print('\\r 2.00M 20% 1.00MB/s 0:00:08\\r 9.90M 99% 2.00MB/s 0:00:05 (xfr#12)')\n"
                "sys.exit(int(sys.argv[-1]))\n"
            )
            script.chmod(0o755)
            reports = []
            progress.transfer([str(script), "0"], reports.append)
            self.assertIn("20%", reports[0])
            self.assertIn("9.90MB", reports[-1])
            self.assertIn("2.00MB/s", reports[-1])
            self.assertNotIn("99%", reports[-1])
            with redirect_stdout(StringIO()) as output:
                with self.assertRaises(subprocess.CalledProcessError) as error:
                    with progress.stage("传输") as update:
                        progress.transfer([str(script), "23"], update)
            self.assertEqual(error.exception.returncode, 23)
            self.assertIn("失败", output.getvalue())
            self.assertNotIn("完成", output.getvalue())

    def test_interrupt_is_not_reported_as_success(self):
        with redirect_stdout(StringIO()) as output:
            with self.assertRaises(KeyboardInterrupt):
                with progress.stage("校验"):
                    raise KeyboardInterrupt
        self.assertIn("中断", output.getvalue())
        self.assertNotIn("完成", output.getvalue())
