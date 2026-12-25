"""Find the tested compiler locally before offering a verified download."""
import hashlib
import http.client
from pathlib import Path
import tempfile
import urllib.request

from . import build, store

ARCHIVE = "gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz"
SHA256 = "3b6465fb91564b54bbdf9578b4cc3aa198dd363f7a43820eab06ea2932c8e0bf"
SIZE = 117896452
MIRROR = "https://hf-mirror.com/csukuangfj/sherpa-ncnn-toolchains/resolve/main/" + ARCHIVE
ARM = ("https://developer.arm.com/-/cdn-downloads/permalink/"
       "legacy-linaro-gnu-toolchains/7.5-2019.12/" + ARCHIVE)
SOURCES = (("HF Mirror", MIRROR), ("Arm", ARM))
FALLBACK = "https://developer.arm.com/Downloads/-/Legacy%20Linaro%20GNU%20Toolchains"


def checked(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        header = f.read(512)
        if b"<html" in header.lower() or b"<!doctype html" in header.lower():
            raise ValueError("收到的是网页，可能是重定向或网络登录页。")
        if size != SIZE:
            raise ValueError(f"工具链大小不符：收到 {size:,} 字节，应为 {SIZE:,} 字节，请重新下载。")
        f.seek(0)
        actual = hashlib.file_digest(f, "sha256").hexdigest()
        if actual != SHA256:
            raise ValueError(f"工具链 SHA-256 不一致，未安装。\n实际：{actual}\n预期：{SHA256}")
    return path


def local():
    for folder in (build.PROJECT, Path.home() / "Downloads", store.home() / "downloads"):
        path = folder / ARCHIVE
        if path.is_file():
            try:
                return checked(path)
            except (ValueError, OSError) as exc:
                print(f"已跳过 {path}：{exc}")
    return None


def _fetch(url, path):
    with urllib.request.urlopen(url, timeout=30) as response, path.open("wb") as file:
        while file.tell() <= SIZE:
            chunk = response.read(min(1024 * 1024, SIZE + 1 - file.tell()))
            if not chunk:
                break
            file.write(chunk)
            if file.tell() % (10 * 1024 * 1024) == 0:
                print(f"已下载 {file.tell() // (1024 * 1024)} MiB", flush=True)
    checked(path)


def download():
    folder = store.home() / "downloads"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / ARCHIVE
        for label, url in SOURCES:
            print(f"正在从 {label} 下载 Linaro GCC 7.5（112.4 MiB）…", flush=True)
            try:
                _fetch(url, path)
            except (OSError, http.client.HTTPException, ValueError) as exc:
                print(f"{label} 下载或校验失败：{exc}", flush=True)
                continue
            path.replace(folder / ARCHIVE)
            print(f"{label} 下载完成，SHA-256 校验通过。")
            return folder / ARCHIVE
        raise ValueError("所有下载源均失败，请手动选择工具链。")
