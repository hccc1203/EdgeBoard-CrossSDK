"""Chinese terminal wizard. OpenSSH handles passwords directly."""
import argparse
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tarfile

from . import build, collect, store, toolchain, workspace
from .cli import main

BANNER = """
╔════════════════════════════════════════╗
║           EdgeBoard-CrossSDK           ║
║        智能车交叉编译环境配置工具      ║
╚════════════════════════════════════════╝"""
OPTIONS = """
请选择操作：

  [1] 从零配置交叉编译环境
  [2] 导入已有 SDK
  [3] 导出当前 SDK
  [4] 检查开发环境
  [5] 创建智能车工程
  [6] 管理板卡连接
  [0] 退出
"""


class Back(Exception):
    pass


def ask(prompt, default=""):
    hint = f" [{default}]" if default else ""
    value = input(f"{prompt}{hint}：").strip()
    if value == "0":
        raise Back
    return value or default


def confirm(prompt, default=False):
    while True:
        reply = ask(prompt + (" (Y/n)" if default else " (y/N)")).lower()
        if reply in ("y", "yes", "是"):
            return True
        if reply in ("n", "no", "否"):
            return False
        if not reply:
            return default
        print("请输入 y 或 n。")


def path_input(prompt, default=""):
    value = ask(prompt, str(default))
    if not value:
        raise Back
    if value[0] in "'\"" and value.endswith(value[0]):
        value = value[1:-1]
    if re.match(r"^[a-zA-Z]:[\\/]", value):
        value = "/mnt/" + value[0].lower() + "/" + value[3:].replace("\\", "/")
    return Path(value.replace("\\ ", " ")).expanduser().absolute()


def current():
    try:
        return store.selected().name
    except ValueError:
        return None


def choose_host():
    raw = ask("板卡 IP、用户名@地址或 SSH 别名", workspace.read_state().get("board", ""))
    if not raw:
        raise Back
    return workspace.address(raw)


def ensure_tools():
    required = ("cmake", "ninja", "pkg-config", "rsync", "ssh", "readelf")
    missing = [name for name in required if not (Path("/usr/bin") / name).is_file()]
    if missing:
        print("缺少主机工具：" + "、".join(missing))
        if not confirm("通过 sudo apt-get 在 Ubuntu 中安装所需依赖？"):
            raise Back
        subprocess.run([build.PROJECT / "install.sh", "--deps"], check=True)


def select_tools():
    try:
        found = toolchain.local()
        if found:
            print(f"已找到并校验工具链：{found}")
            return found
        if confirm("未找到工具链，自动下载并校验 Linaro GCC 7.5（优先 HF Mirror，备用 Arm）？", True):
            return toolchain.download()
    except (OSError, ValueError) as error:
        print(f"自动获取工具链失败：{error}")
    print(f"镜像直链：{toolchain.MIRROR}\nArm 官方归档：{toolchain.FALLBACK}\n文件名：{toolchain.ARCHIVE}")
    print("可粘贴完整文件路径或下载文件夹，无需解压。输入 0 返回。")
    while True:
        path = path_input("工具链路径（支持 Windows 路径）")
        if path.is_dir() and (path / toolchain.ARCHIVE).is_file():
            path = path / toolchain.ARCHIVE
        if path.is_dir() and (path / "bin/aarch64-linux-gnu-g++").is_file():
            return path
        if not path.is_file():
            print(f"未找到工具链：{path}")
            continue
        try:
            return toolchain.checked(path)
        except (OSError, ValueError) as error:
            print(error)


def setup():
    if current():
        print("已有可用的 SDK。直接创建工程请返回后选 5，新建版本不会覆盖原 SDK。")
    ensure_tools()
    machine = choose_host()
    with collect.connection(machine):
        info = collect.board_info(machine)
        print(f"已连接 {machine} · {info['firmware']} · {info['libc']} · GCC {info['gcc']}")
        version = info["firmware"].lower()
        default = version if re.fullmatch(r"w[\d.]+", version) else "edgeboard"
        name = store.name(ask("SDK 名称", default))
        if (store.home() / "sdks" / name).exists():
            if confirm("该版本已安装，切换到它并记住此板卡？", True):
                store.activate(store.selected(name))
                workspace.set_board(machine)
                print(f"已启用 {name}，无需重复采集。")
            return
        tools = select_tools()
        # Use the same SSH connection for detection, rsync and driver checks.
        args = argparse.Namespace(host=machine, name=name, sysroot=None,
                                  include=[], toolchain=tools)
        dest = collect.install(args)
    workspace.set_board(machine)
    print(f"已启用 {dest.name}，默认板卡 {machine}。选 5 创建工程。")


def import_sdk():
    print("导入会执行包内编译器，请只使用可信且有权使用的 SDK 包。")
    archive = path_input("SDK 文件路径")
    if not archive.is_file():
        raise ValueError(f"找不到 SDK 包：{archive}")
    print("正在解压、校验并试编译…", flush=True)
    if not main(["sdk", "import", str(archive)]):
        print("离线编译已就绪。选 5 创建工程，选 6 设置部署板卡。")


def export_sdk():
    name = store.selected().name
    print("导出包包含工具链和板端库，分享前请确认第三方分发许可。")
    target = path_input("导出文件或已有目录", Path.cwd() / f"edgeboard-sdk-{name}.tar.gz")
    if target.is_dir():
        target = target / f"edgeboard-sdk-{name}.tar.gz"
    if not target.name.endswith((".tar.gz", ".tgz", ".tar.xz")):
        raise ValueError("请指定 .tar.gz、.tgz 或 .tar.xz 文件")
    if target.exists():
        raise ValueError("目标文件已存在，请换一个文件名。")
    print("正在校验并导出…", flush=True)
    if not main(["sdk", "export", name, "-o", str(target)]):
        print("导出完成。")


def doctor():
    if current():
        print("正在校验 SDK 并试编译，离线使用无需连接板卡。", flush=True)
        if not main(["doctor"]):
            print("本地 SDK 检查通过。")
    else:
        print("尚未启用 SDK，已安装的版本如下。若列表为空，请先选 1 或 2。")
        main(["sdk", "list"])
        for tool in ("cmake", "ninja", "pkg-config", "ssh", "rsync"):
            print(f"{tool}: {shutil.which(tool) or '未安装'}")
    if confirm("是否也检查板卡的开发环境？"):
        main(["doctor", "--host", choose_host()])


def new_project():
    dest = path_input("工程目录（请使用新目录）", "~/workspace/MyCar")
    dest = workspace.new_project(dest)
    print(f"已创建巡线工程：{dest}")
    if current() and confirm("现在编译模拟巡线程序？", True):
        main(["build", str(dest), "-j", "4"])
    print(f"进入工程：cd {shlex.quote(str(dest))}")
    if not current():
        print("请先选 1 或 2 准备 SDK。")
    if not workspace.read_state().get("board"):
        print("部署前请选 6 设置默认板卡。")
    print("在工程目录中依次使用 edgeboard build、edgeboard deploy、edgeboard run。")


def connections():
    print("只保存 SSH 地址，密码由 SSH 处理。裸 IPv4 默认使用 edgeboard 用户。")
    print("[1] 设置或更换默认板卡   [2] 测试连接   [3] 清除默认板卡   [0] 返回")
    option = ask("请选择")
    if option == "1":
        machine = choose_host()
        workspace.set_board(machine)
        print(f"已保存 {machine}")
    elif option == "2":
        print(collect.board_info(workspace.board()))
    elif option == "3":
        workspace.set_board(None)
        print("默认板卡已清除。")
    else:
        print("请输入 0 到 3 之间的数字。")


def show(sdk=None, initial=None):
    if sdk:
        raise ValueError("菜单使用当前启用的 SDK。请先用 edgeboard sdk use 切换。")
    actions = {"1": setup, "2": import_sdk, "3": export_sdk, "4": doctor,
               "5": new_project, "6": connections}
    while True:
        print(BANNER)
        print(f"  当前 SDK：{current() or '未配置'}    默认板卡：{workspace.read_state().get('board', '未设置')}")
        try:
            if initial:
                option, initial = initial, None
            else:
                print(OPTIONS)
                option = input("请输入选项：").strip()
            if option == "0":
                return 0
            if option not in actions:
                print("请输入 0 到 6 之间的数字。")
                continue
            print("输入 0 可返回主菜单。")
            actions[option]()
        except (Back, KeyboardInterrupt):
            print("\n已返回主菜单。")
        except EOFError:
            print()
            return 0
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, tarfile.TarError) as error:
            print(f"操作未完成：{error}")
