"""Find the tested compiler locally before offering a verified download."""
import hashlib
from pathlib import Path
import tempfile
import urllib.request

from . import build, store

ARCHIVE = "gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz"
SHA256 = "3b6465fb91564b54bbdf9578b4cc3aa198dd363f7a43820eab06ea2932c8e0bf"
URL = "https://releases.linaro.org/components/toolchain/binaries/7.5-2019.12/aarch64-linux-gnu/" + ARCHIVE
FALLBACK = "https://developer.arm.com/Downloads/-/Legacy%20Linaro%20GNU%20Toolchains"


def checked(path):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise ValueError(f"{path} 与实测工具链的 SHA-256 不一致，请重新获取官方文件")
    return path


def local():
    for folder in (build.PROJECT, Path.home() / "Downloads", store.home() / "downloads"):
        path = folder / ARCHIVE
        if path.is_file():
            return checked(path)
    return None


def download():
    folder = store.home() / "downloads"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / ARCHIVE
        print("正在下载 Linaro GCC 7.5（约 112 MiB）…", flush=True)
        with urllib.request.urlopen(URL, timeout=15) as response, path.open("wb") as file:
            for index in range(130):
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                file.write(chunk)
                if index % 10 == 9:
                    print(f"已下载 {index + 1} MiB", flush=True)
            else:
                raise ValueError("下载大小超出预期")
        checked(path).replace(folder / ARCHIVE)
    return folder / ARCHIVE
