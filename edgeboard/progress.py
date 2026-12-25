"""Small, line-oriented status updates for SDK creation."""
from contextlib import contextmanager
import re
import subprocess
import sys
import threading
import time


@contextmanager
def stage(label, *, waiting="", interval=None):
    """Report elapsed time even while a blocking operation produces no output."""
    start = time.monotonic()
    latest = ("", start)
    stop = threading.Event()
    delay = interval or (3 if sys.stdout.isatty() else 10)

    def update(detail):
        nonlocal latest
        if detail != latest[0]:
            latest = (detail, time.monotonic())

    def heartbeat():
        while not stop.wait(delay):
            detail, changed = latest
            now = time.monotonic()
            message = detail or waiting
            if waiting and now - changed >= 30:
                message += f"（{int(now - changed)} 秒没有新进度，请检查连接或终端提示）"
            print(f"  {label} · 已用 {int(now - start)} 秒  {message}".rstrip(), flush=True)

    print(f"{label} …", flush=True)
    worker = threading.Thread(target=heartbeat, daemon=True)
    worker.start()
    outcome = "中断"
    try:
        yield update
        outcome = "完成"
    except Exception:
        outcome = "失败"
        raise
    finally:
        stop.set()
        worker.join()
        seconds = time.monotonic() - start
        print(f"  {outcome} · {seconds:.1f} 秒  {latest[0]}".rstrip(), flush=True)


def transfer(cmd, update):
    # Keep stderr attached for SSH prompts and real diagnostics. Read rsync's
    # carriage-return updates without printing one line per small header file.
    args = [cmd[0], "--info=progress2,name0", "--no-inc-recursive", "--outbuf=L", "-h", *cmd[1:]]
    summary = None
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True, errors="replace") as proc:
        try:
            for line in proc.stdout:
                match = re.match(r"\s*(\S+)\s+(\d+%)\s+(\S+/s)\s+", line)
                if match:
                    size, percent, speed = match.groups()
                    update(f"已传 {size}B · {percent} · {speed}")
                    # Skipped entries and symlinks can leave rsync at 99% on success.
                    summary = f"已传 {size}B · {speed}"
            if proc.wait():
                raise subprocess.CalledProcessError(proc.returncode, args)
            if summary:
                update(summary)
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            raise
