# EdgeBoard-CrossSDK

[![ARM64 CI](https://github.com/hccc1203/EdgeBoard-CrossSDK/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/hccc1203/EdgeBoard-CrossSDK/actions/workflows/test.yml)
[![Host: Ubuntu 24.04 WSL2](https://img.shields.io/badge/WSL2-Ubuntu_24.04-e95420)](docs/wsl.md)
[![Target: ARM64 W23.08.3](https://img.shields.io/badge/ARM64-W23.08.3-116b68)](docs/usage.md)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-306998)](docs/wsl.md)
[![License: Learning and competition only](https://img.shields.io/badge/License-Learning_%26_Competition_Only-80521c)](LICENSE)

**在电脑上编译智能车 C++ 工程，在 EdgeBoard 上运行。** 首次通过 SSH 从自己的板卡采集开发环境，之后可以断开板卡，在 WSL2 里改代码、编译和链接。需要上车测试时，再上传 ARM64 程序。

在 RunACCM2025 的一次对比中，修改 `standard.cpp` 后重新编译和链接，耗时从 **18.14 秒降至 5.34 秒**。

[从零安装 WSL2](docs/wsl.md) · [复制巡线模板](templates/smartcar/README.md) · [接入已有工程](docs/usage.md) · [提交问题](https://github.com/hccc1203/EdgeBoard-CrossSDK/issues/new/choose)

> 本项目仅供学生、教学实验室及指导教师在[许可范围](LICENSE)内学习、教学和参加竞赛。禁止未经授权的商业使用。仓库提供源码和示例，交叉工具链、厂商库和模型需自行取得。

## 第一次使用

已安装 Ubuntu 24.04 和 Git？打开 Ubuntu 终端：

```bash
git clone https://github.com/hccc1203/EdgeBoard-CrossSDK.git
cd EdgeBoard-CrossSDK
./install.sh
```

```text
╔════════════════════════════════════════╗
║           EdgeBoard-CrossSDK           ║
║        智能车交叉编译环境配置工具      ║
╚════════════════════════════════════════╝

  [1] 从零配置交叉编译环境
  [2] 导入已有 SDK
  [3] 导出当前 SDK
  [4] 检查开发环境
  [5] 创建智能车工程
  [6] 管理板卡连接
  [0] 退出
```

首次连板选 **1**，输入板卡 IP，按提示配置。已有可信的 SDK 包就选 **2** 导入，再选 **6** 保存板卡地址。选 **5** 新建工程并按回车编译。以后可运行 `edgeboard menu` 回到菜单。

采用默认工程目录时，日常只需：

```bash
cd ~/workspace/MyCar
edgeboard build
edgeboard deploy
edgeboard run
```

`deploy` 只上传当前工程唯一的 ARM64 发布程序。`run` 才会在同一板卡启动该目录上次成功部署的程序。若找不到命令，请执行 `export PATH="$HOME/.local/bin:$PATH"`。详见[菜单与快捷命令](docs/usage.md#中文菜单)。

## 手动配置和已有工程

| 你的情况 | 从这里开始 |
| --- | --- |
| 只有一台 Windows 电脑和一块板卡 | [安装 Ubuntu、连接板卡、下载工具链](docs/wsl.md) |
| 实验室已有可信且获准使用的 SDK 包 | [离线导入](docs/usage.md#离线导入) |
| 已有能在板卡上编译的 CMake 工程 | [处理编译参数与依赖搜索路径](docs/usage.md#接入自己的项目) |
| 想从一个能运行的智能车例子开始 | [单行巡线：模拟输入与可选摄像头](templates/smartcar/README.md) |

已有 x86_64 Ubuntu 24.04、能原生编译的赛事版板卡和 [Linaro 7.5 工具链压缩包](docs/wsl.md)时，在电脑终端执行以下命令。将板卡地址和工具链路径换成自己的值。`--deps` 会通过 sudo apt-get 安装 Ubuntu 系统依赖。

```bash
git clone https://github.com/hccc1203/EdgeBoard-CrossSDK.git
cd EdgeBoard-CrossSDK
./install.sh --deps
export PATH="$HOME/.local/bin:$PATH"

board=edgeboard@192.168.31.200
toolchain=~/Downloads/gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz
edgeboard doctor --host "$board"
edgeboard sdk create --host "$board" --name w23.08.3 --toolchain "$toolchain"
```

SDK 创建成功后，日常开发只需以下三步。编译在电脑完成，部署只上传指定文件，最后一条命令在板端运行示例。

```bash
edgeboard build templates/smartcar -j 4
edgeboard deploy templates/smartcar/build-arm64/w23.08.3/smartcar --host "$board" --dir smartcar-demo
edgeboard run smartcar --host "$board" --dir smartcar-demo
```

默认示例使用模拟灰度行，无需摄像头、模型和下位机。预期输出：

```text
offset_px=-40
offset_px=0
offset_px=40
PASS: left, center, right, lost, overexposed
```

## 编译环境怎么工作

```mermaid
flowchart TB
    board["EdgeBoard · 头文件、库、依赖配置"] -->|"首次 SSH 采集"| sdk
    archive["可信 SDK 包"] -->|"离线导入"| sdk
    subgraph host["电脑 · x86_64 Linux"]
        sdk["本地 SDK · 工具链 + 板端开发文件副本"]
        src["智能车 CMake 工程"] --> build["CMake + Ninja 交叉编译"]
        sdk --> build
        build --> check["检查 ARM64 架构和库版本"]
    end
    sdk -->|"按需导出"| pack["本地备份"]
    check -->|"SSH / rsync 部署"| app["EdgeBoard · ARM64 程序"]
    app -->|"显式运行"| devices["相机、NNA、串口"]
```

一台电脑可以保存多套 SDK。通过 `edgeboard sdk list` 查看版本，`edgeboard sdk use w23.08.3` 切换。构建结果保存在工程内的 `build-arm64/<SDK 名称>/`，调试版使用独立目录。

## 编译性能实测

![板端与 WSL2 编译耗时，单位秒。全量 49.82 对 19.14，增量 18.14 对 5.34。](docs/build-times.svg)

| 操作 | 板端原生 · Make | 电脑交叉 · Ninja | 节省时间 | 加速比 |
| --- | ---: | ---: | ---: | ---: |
| 全量编译及链接 | 49.82 s | 19.14 s | 30.68 s | 2.60× |
| 重编 standard.cpp 并链接 | 18.14 s | 5.34 s | 12.80 s | 3.40× |

两端各测一次，使用同一份 RunACCM2025 源码，GCC 7.5.0、Release、5 路并行、`-O3 -march=armv8-a`，关闭 LTO。增量测试在临时副本的 standard.cpp 末尾增加一行注释。计时不含配置和传输。结果反映两套开发环境的整体差异，具体耗时随硬件及工程变化。[查看原始数据](docs/build-times.json)

## 验证范围

- **已实测**：Ubuntu 24.04 WSL2 → 赛事版 W23.08.3，板端 Ubuntu 18.04.6、glibc 2.27。完成 SDK 采集、在同一 WSL2 的新目录离线导入、完整工程编译和板端部署。
- **板端验证**：Hello World、OpenCV 3.4.8、设备认证和动态依赖检查通过。独立的 RunACCM2025 推理工具完成 PPNC 2.0.0、ONNX Runtime 1.13.1 和 NMS 单帧及连续调用。该应用和模型不包含在本仓库中。
- **待验证**：独立虚拟机、其他固件、新模板的实际摄像头输入及整车运行。CI 使用通用 ARM64 工具链和 QEMU，不覆盖厂商硬件。

[使用与排错指南](docs/usage.md) 包含 PPNC 缺库修复、SSH 排查、离线补采、AI 模型预链接和卸载方法。

## 使用许可

本项目采用[学习与竞赛使用许可协议 1.0](LICENSE)，允许符合条件的使用者为规定用途修改和免费分享，保留声明并标注修改。正常竞赛奖金不影响使用资格。该许可限制用途，不属于 [OSI 定义的开源许可](https://opensource.org/osd)。

[第三方声明](THIRD_PARTY_NOTICES.md) 说明了工具源码和用户生成的 SDK 包之间的区别。导出功能不授予再分发厂商二进制文件的权利。
