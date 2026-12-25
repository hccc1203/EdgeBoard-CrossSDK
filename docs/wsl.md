# 从 Windows 安装 WSL2 到板端第一次巡线

目标是在 EdgeBoard 上看到 `offset_px=-40`、`0`、`40` 和 `PASS`。不需要摄像头、串口或训练模型。本文假设电脑是 x86_64，板卡为赛事版 W23.08.3。请先阅读[学习与竞赛使用许可](../LICENSE)。

已有 Ubuntu 24.04 x86_64 虚拟机可从第 2 步开始。已有可用的授权 SDK 包可跳至第 5 步的导入路线。

## 1. 在 Windows 安装 Ubuntu

在 Windows 11 或支持 WSL2 的 Windows 10 上，以管理员身份打开 **PowerShell**：

```powershell
wsl --list --online
wsl --install -d Ubuntu-24.04
```

按提示重启。首次打开 Ubuntu 时设置 Linux 用户名和密码，输入密码时没有字符回显是正常的。回到 PowerShell 检查版本：

```powershell
wsl --list --verbose
```

Ubuntu-24.04 的 VERSION 应为 2。若显示 1，先备份已有数据，再用 `wsl --set-version Ubuntu-24.04 2` 转换。使用列表中的实际发行版名。安装或虚拟化失败时参阅 [Microsoft WSL 安装说明](https://learn.microsoft.com/zh-cn/windows/wsl/install)。

## 2. 在 Ubuntu 终端安装工具

从这里开始，除特别标注外，所有命令均在电脑的 **Ubuntu 终端**运行。使用 [Linux 文件系统](https://learn.microsoft.com/zh-cn/windows/wsl/filesystems) 中的 ~/workspace 保存仓库和构建目录，避免 Windows 挂载盘的软链接、权限和性能问题。

```bash
uname -m
python3 --version
df -h ~
sudo apt-get update
sudo apt-get install -y git python3 openssh-client rsync
mkdir -p ~/workspace
cd ~/workspace
git clone https://github.com/hccc1203/EdgeBoard-CrossSDK.git
cd EdgeBoard-CrossSDK
export PATH="$HOME/.local/bin:$PATH"
./install.sh
```

预期为 x86_64、Python 3.12 或更新版本，最后显示中文菜单。预留至少 8 GB 空间较方便。实测一份 SDK 约 2.8 GB，导入、导出还需要临时空间。

在菜单中选 **1** 从板卡采集，或选 **2** 导入已有包，之后选 **5** 创建工程、选 **6** 管理板卡。已成功配置可直接跳到第 6 步。若想跟随后面的手动命令，按 **0** 退出菜单，再运行 `./install.sh --deps`。

- `--deps` 用 sudo apt-get 在 Ubuntu 系统内安装 CMake、Ninja、pkg-config 等依赖。已有依赖时可只运行 `./install.sh --no-menu`，它只建立用户命令软链接。不要用 sudo 执行整个脚本。
- 若新开终端找不到命令，可将上面的 export 行写入 ~/.bashrc，或在仓库根目录使用 `./bin/edgeboard`。
- SDK 默认存入 ~/.local/share/edgeboard，除非设置了 EDGEBOARD_HOME。

## 3. 确认能连接自己的板卡

板卡需要已有可用的开发环境、SSH 和 rsync。接通电源，通过路由器设备列表或板端 `hostname -I` 确认地址。示例 IP 请换成你自己的。

```bash
board=edgeboard@192.168.31.200
edgeboard doctor --host "$board"
```

首次连接前核对 SSH 主机指纹。输入的是板卡账户密码。换终端后需重新设置 board 变量。使用非标准端口时可在 ~/.ssh/config 配置别名。

实测输出包含 aarch64、glibc 2.27、GCC 7.5.0、W23.08.3 和 /usr/bin/rsync。OpenCV 3.4.8 报 `opencv4: no .pc` 是正常现象。此时还不需要本地 SDK。

## 4. 准备交叉工具链

菜单优先尝试 [HF Mirror 镜像直链](https://hf-mirror.com/csukuangfj/sherpa-ncnn-toolchains/resolve/main/gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz)，下载或校验失败后自动尝试 Arm。手动下载可在 Windows 浏览器打开上述镜像，或到 [Arm 历史 Linaro 工具链](https://developer.arm.com/Downloads/-/Legacy%20Linaro%20GNU%20Toolchains) 找到 7.5-2019.12，下载以下 Linux x86_64 主机、AArch64 小端目标的压缩包。不要选 mingw32、aarch64_be 或 arm-linux-gnueabihf。

```text
gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz
```

在 Ubuntu 运行以下命令，资源管理器打开后把压缩包复制进去，保留原文件名，不用解压。

```bash
mkdir -p ~/Downloads
explorer.exe "$(wslpath -w ~/Downloads)"
```

在 Ubuntu 核对下载：

```bash
toolchain=~/Downloads/gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz
sha256sum "$toolchain"
```

本项目实测包 SHA-256 为 `3b6465fb91564b54bbdf9578b4cc3aa198dd363f7a43820eab06ea2932c8e0bf`。该值只用于对比本次测试版本，文件来源和厂商校验信息请以下载页面为准。

若两个来源均失败，请保留当前输入框。用浏览器下载对应文件（117,896,452 字节，约 112.4 MiB），无需解压。复制完整路径，例如 `C:\Users\你的用户名\Downloads\gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz`，粘贴到提示符后回车。虚拟机请先将文件复制进虚拟机，再粘贴 Linux 路径。不要填写报错中的临时路径，也不要改动校验值。

## 5. 选择一种方式准备 SDK

**使用自己的板卡**，在第 3、4 步的同一个终端运行：

```bash
edgeboard sdk create --name w23.08.3 --host "$board" --toolchain "$toolchain"
```

采集期间保持板卡在线。菜单 1 和 `edgeboard sdk create` 都会显示 7 个阶段：准备工具链、同步文件、修复软链接、检查依赖、生成清单、复核完整性、试编译 hello。成功后自动启用 SDK。日常修改代码无需再次采集。

长步骤在交互终端每 3 秒报告一次，重定向到日志时每 10 秒一次。同步阶段的百分比、已传数据量和速度来自 rsync，仅代表文件传输。列文件时可能暂时没有百分比。若 30 秒没有新进度，先查看是否在等待 SSH 密码，再检查板卡供电及网络。耗时更新只代表程序仍在等待。按 Ctrl+C 可取消本次创建，原有 SDK 保持可用。

**使用实验室已有的可信 SDK**，无需连接板卡或另下工具链。在新电脑准备本仓库、Python 3.12+ 和相同 Ubuntu 基础环境，运行 `./install.sh` 并设置 PATH 即可，不需要联网安装编译依赖。将下一条命令里的文件名替换为实际路径。导入会运行包内工具，只使用有权使用且来源可信的包。

```bash
edgeboard sdk import ~/Downloads/edgeboard-sdk-w23.08.3-linux-x86_64.tar.gz
```

两条路线最终都执行：

```bash
edgeboard sdk list
edgeboard doctor
```

预期看到 `* w23.08.3` 和 ARM64 检查通过。若名称不同，后续产物路径也要使用相同名称。需要算法库的队伍可再执行 `edgeboard doctor --require ppnc onnx glib-2.0 libserial`。

## 6. 编译、上传、运行

回到仓库根目录，前三条命令在电脑运行，最终的巡线程序由 SSH 在板卡上启动。

```bash
cd ~/workspace/EdgeBoard-CrossSDK
edgeboard build templates/smartcar -j 4
edgeboard check templates/smartcar/build-arm64/w23.08.3/smartcar
board=edgeboard@192.168.31.200
edgeboard deploy templates/smartcar/build-arm64/w23.08.3/smartcar --host "$board" --dir smartcar-demo
edgeboard run smartcar --host "$board" --dir smartcar-demo
```

上传目标是板端 ~/smartcar-demo/smartcar。出现 `PASS: left, center, right, lost, overexposed` 即完成首次验证。电脑直接执行 ARM64 文件会报架构不匹配。接下来可[复制模板并接入摄像头](../templates/smartcar/README.md)。

## 常见卡点

| 现象 | 处理方法 |
| --- | --- |
| WSL 安装停滞 | 在管理员 PowerShell 尝试 `wsl --install --web-download -d Ubuntu-24.04` |
| `No route to host` | 在 Windows PowerShell 执行 `Test-NetConnection 192.168.31.200 -Port 22`，核对实际地址、板卡供电和网络 |
| `Permission denied` | 先单独运行 `ssh "$board"` 检查账户、密钥和密码 |
| 找不到 libPVROCL.so | 执行 `edgeboard sdk repair --host "$board"`，再执行 `edgeboard doctor --require ppnc` |
| SDK 已存在 | 用 `edgeboard sdk use w23.08.3` 切换，更新固件时用新名称创建 |

更多操作见[命令与工程接入指南](usage.md)。提交 [Issue](https://github.com/hccc1203/EdgeBoard-CrossSDK/issues/new/choose) 时请先移除敏感信息。
