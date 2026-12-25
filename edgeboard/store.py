"""On-disk format and staged SDK installation."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value):
        raise ValueError(f"无效 SDK 名称 {value!r}")
    return value


def home():
    return Path(os.environ.get("EDGEBOARD_HOME", "~/.local/share/edgeboard")).expanduser().resolve()


def selected(key=None):
    if not key:
        active = home() / "active"
        if not active.exists():
            raise ValueError("尚未选择 SDK，请先执行 sdk create、import 或 use")
        key = active.read_text().strip()
    root = home() / "sdks" / name(key)
    if not (root / "manifest.json").is_file():
        raise ValueError(f"找不到 SDK {key}")
    return root


def activate(root):
    with tempfile.NamedTemporaryFile(dir=home(), mode="w", delete=False) as f:
        f.write(root.name)
    os.replace(f.name, home() / "active")


def install(populate, probe):
    sdks = home() / "sdks"
    sdks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=sdks) as tmp:
        root = Path(tmp) / "sdk"
        root.mkdir()
        meta = populate(root) or verify(root)
        dest = sdks / name(meta["name"])
        if dest.exists():
            raise ValueError(f"{dest} 已存在，请保留原版本并换名创建")
        probe(root)
        root.rename(dest)
    activate(dest)
    return dest


def check_link(path, root):
    if path.is_symlink():
        if os.path.isabs(os.readlink(path)) or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"链接指向 SDK 以外: {path}")


def relocate(root):
    links = [p for p in root.rglob("*") if p.is_symlink()]
    for p in links:
        target = os.readlink(p)
        if target.startswith("/"):
            relative = os.path.relpath(root / target.lstrip("/"), p.parent)
            p.unlink()
            p.symlink_to(relative)
    for p in links:
        check_link(p, root)


def inventory(root, update=None):
    records = {}
    entries = sorted(root.rglob("*"))
    for index, p in enumerate(entries, 1):
        key = p.relative_to(root).as_posix()
        if p.is_symlink():
            check_link(p, root)
            records[key] = ["link", os.readlink(p)]
        elif p.is_file() and key != "manifest.json":
            with p.open("rb") as f:
                records[key] = ["file", bool(p.stat().st_mode & 0o111),
                                hashlib.file_digest(f, "sha256").hexdigest()]
        if update and (index % 100 == 0 or index == len(entries)):
            update(f"已扫描 {index:,}/{len(entries):,} 项")
    return records


def seal(root, info, update=None):
    data = dict(info, format=1, target="aarch64-linux-gnu", files=inventory(root, update))
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        pending = Path(tmp) / "manifest.json"
        pending.write_text(json.dumps(data, sort_keys=True, indent=2))
        pending.replace(root / "manifest.json")


def verify(root, update=None):
    manifest = root / "manifest.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("缺少 manifest.json")
    data = json.loads(manifest.read_text())
    if (not isinstance(data, dict) or data.get("format") != 1
            or data.get("target") != "aarch64-linux-gnu" or not isinstance(data.get("files"), dict)):
        raise ValueError("SDK 格式或目标架构错误")
    name(data.get("name"))
    actual = inventory(root, update)
    expected = data["files"]
    for key in actual.keys() | expected.keys():
        if key not in actual or actual[key] != expected.get(key):
            raise ValueError(f"校验失败: {key}")
    return data


def export(root, output):
    verify(root)
    if output.resolve().is_relative_to(root.resolve()):
        raise ValueError("输出文件不能放在 SDK 内")
    with output.open("xb") as stream:
        try:
            compression = (dict(mode="w:gz", compresslevel=1)
                           if output.name.endswith((".tar.gz", ".tgz")) else dict(mode="w:xz", preset=3))
            with tarfile.open(fileobj=stream, **compression) as tf:
                for p in sorted(root.rglob("*")):
                    info = tf.gettarinfo(str(p), p.relative_to(root).as_posix())
                    if info.islnk():
                        # Preserve bytes, never require hardlink extraction on another PC.
                        info.type = tarfile.REGTYPE
                        info.linkname = ""
                        info.size = p.stat().st_size
                    info.uid = info.gid = 0
                    info.uname = info.gname = ""
                    if info.isfile():
                        with p.open("rb") as f:
                            tf.addfile(info, f)
                    else:
                        tf.addfile(info)
        except BaseException:
            output.unlink(missing_ok=True)
            raise


def unpack(archive, root):
    # Only ordinary files and directories can exist while writing file data.
    seen, links = set(), []
    with tarfile.open(archive, "r:*") as tf:
        for item in tf:
            key = PurePosixPath(item.name)
            if not key.parts or key.is_absolute() or ".." in key.parts or key in seen:
                raise ValueError(f"非法或重复路径 {item.name}")
            seen.add(key)
            if item.issym() and not os.path.isabs(item.linkname):
                links.append(item)
            elif item.isfile() or item.isdir():
                tf.extract(item, root, filter="data")
            else:
                raise ValueError(f"不支持的归档项 {item.name}")
    for item in links:
        (root / item.name).parent.mkdir(parents=True, exist_ok=True)
    for item in links:
        (root / item.name).symlink_to(item.linkname)
    return verify(root)
