# 命令与工程接入指南

[项目首页](../README.md) · [从零安装 WSL2](wsl.md) · [巡线模板](../templates/smartcar/README.md)

在 x86_64 Linux 上构建 EdgeBoard 的 ARM64 CMake 工程。第一台电脑从板卡采集开发环境，其他队员可以导入同一份 SDK，在断网时编译。

**实验版**。已在 x86_64 Ubuntu 24.04 WSL2 交叉编译，并在赛事版 EdgeBoard W23.08.3（Ubuntu 18.04、GCC 7.5、glibc 2.27）上通过基础验收。仓库包含工具代码和示例，不含交叉编译器、厂商库或模型。

## 中文菜单

在仓库根目录运行 `./install.sh`，也可用 `./install.sh 1` 直接进入首次配置。以后运行 `edgeboard menu` 或直接在终端输入 `edgeboard`。无需安装链接时可用 `./bin/edgeboard menu`。主菜单输入 0 退出，操作中输入 0 返回，方括号内是按回车采用的默认值。

| 选项 | 操作 |
| --- | --- |
| 1 从零配置 | 检查主机依赖，缺少时询问是否通过 sudo apt-get 安装。连接板卡读取固件，建议 SDK 名称。已有同名版本时可直接切换。 |
| 2 导入 | 输入可信 SDK 包的路径。支持含空格的 Linux 路径和 Windows 盘符路径。导入会运行包内的编译器。 |
| 3 导出 | 默认在当前目录创建 .tar.gz，也可指定 .tar.xz 或已有目录。不覆盖已有文件。 |
| 4 检查 | 校验当前 SDK、试编译，再按需检查板端环境。 |
| 5 创建工程 | 默认创建 ~/workspace/MyCar，复制最小巡线模板和许可文件，有 SDK 时可立即编译。 |
| 6 管理连接 | 设置、更换、测试或清除默认 SSH 地址。IPv4 默认使用 edgeboard 用户，也接受 user@host 或 ~/.ssh/config 别名。 |

第 1 项依次在仓库根目录、~/Downloads、SDK 根目录下的 downloads 查找实测的 Linaro 压缩包。找不到时可选择自动下载，先试 HF Mirror，再试 Arm。两个来源使用相同的文件大小和 SHA-256 校验，只缓存校验通过的压缩包。若两者均失败，请按 [WSL 教程](wsl.md) 手动下载，粘贴完整文件路径或所在目录。其他版本的可信工具链可通过命令行 `sdk create --toolchain` 显式指定，需自行确认来源及兼容性。

进入工程根目录依次执行 `edgeboard build`、`edgeboard deploy`、`edgeboard run`。快捷部署只在当前 SDK 的发布构建目录中查找可执行文件，不上传参数或模型。多个程序或调试版请显式传入文件路径。快捷运行依据当前目录上次成功部署的记录，切换板卡后请重新部署。SSH 地址和记录存放在 SDK 根目录下的 workspace.json，不保存密码，也不写入导出的 SDK。

## 安装命令行

在 Linux 文件系统（例如 WSL 的 `~/workspace`）中保留本仓库。需要 Python 3.12+。以下命令从仓库根目录运行。

```bash
./install.sh --no-menu
export PATH="$HOME/.local/bin:$PATH"
edgeboard --help
```

不带参数的安装脚本在 ~/.local/bin 创建指向本仓库的链接并打开菜单。`--no-menu` 只安装链接，`--deps` 还会通过 sudo apt-get 安装系统包，这两种模式都不打开菜单。取消安装时删除这个链接即可。SDK 保存在 ~/.local/share/edgeboard/sdks，可用 EDGEBOARD_HOME 更换存储根目录。

## 路线 A · 从一块能编译的板卡生成 SDK

1. 在有网络的电脑安装主机构建工具。板端需已有 SSH、rsync 和工程的开发依赖。非标准 SSH 端口请用 ~/.ssh/config 的主机别名。
2. 从 [Arm 的 Linaro 工具链归档](https://developer.arm.com/Downloads/-/Legacy%20Linaro%20GNU%20Toolchains) 选择 7.5-2019.12 的 `gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz` 作为首选测试版本，核对来源与校验值。也可传入兼容的独立工具链解压目录。不要传 /usr。
3. 在电脑终端执行以下命令，将主机名替换为自己的板卡。SSH 登录信息由 OpenSSH 管理。

```bash
./install.sh --deps
board=edgeboard@192.168.31.200
edgeboard doctor --host "$board"
edgeboard sdk create --host "$board" --name w23.08.3 \
  --toolchain ~/Downloads/gcc-linaro-7.5.0-2019.12-x86_64_aarch64-linux-gnu.tar.xz
edgeboard doctor
edgeboard build examples/hello
edgeboard sdk export w23.08.3
```

生成 edgeboard-sdk-w23.08.3-linux-x86_64.tar.xz。打包前请检查本地采集的开发目录及相关文件的分发许可。不要把生成的 SDK 提交到公开仓库。
如果更在意打包速度，可用 `edgeboard sdk export -o board.tar.gz`。导入时自动识别两种压缩格式。

- `doctor --host` 不要求已有 SDK，在一次 SSH 会话内报告固件、GCC、glibc、各 .pc 模块和 OpenCV 配置位置。某些 OpenCV 安装仅提供 CMake 配置。
- 已探测的一块 W23.08.3 赛事板提供 OpenCV 3.4.8、GLib 2.56.4、libserial 1.0.0、PPNC 2.0.0、ONNX Runtime 1.13.1。此时 `opencv4: no .pc` 正常。OpenCV 配置位于 /usr/local/share/OpenCV，后三个库分别位于 /usr/local/lib 下的 libserial、ppnc、onnx 子目录。CMake 和产物检查的搜索目录见 [library-dirs.txt](../cmake/library-dirs.txt)。
- `create` 用 SSH 和 rsync 只读采集板端开发目录，在本地重写绝对软链接。完整列表见 [collect.py](../edgeboard/collect.py)。依赖放在 /opt 时可追加 `--include /opt/vendor/lib --include /opt/vendor/include`。非标准路径仍需在项目里指定查找方式。
- 也可用 `--sysroot /path/to/mirror` 替换 `--host`，镜像应包含 lib、usr/include、usr/lib、usr/local 等板端目录。这种方式没有实机固件信息。
- 同名 SDK 不覆盖。升级时换名创建，例如 w23.08.3-v2。归档含工具链、板端库、CMake 模块、Ninja、pkg-config、主机工具的部分运行库和文件清单。默认不收集板端用户目录。模型和业务源码另行提供。

### PPNC 链接时报 libPVROCL.so not found 或 clGetPlatformIDs 未定义

PPNC 2.0.0 的 pkg-config 描述没有列出全部驱动依赖。新版通过 SSH 创建 SDK 时会查询板端动态加载器，补采基础目录之外的运行库。已有 SDK 在原电脑执行以下命令即可，无需重新传输整个 sysroot。

```bash
edgeboard sdk repair --host "$board"
edgeboard doctor --require ppnc
edgeboard build examples/components
```

补采先核对本地清单、板端固件和 glibc，再把缺少的 ARM64 动态库按加载名称放入 SDK 的 sysroot/usr/lib，更新校验清单。此操作不修改板卡。多次执行只会补缺。若板端自身也缺库，请先检查原始镜像和运行环境。修复后重新导出。仅在有权分发包内全部文件时才可转交队员。

### WSL 提示 No route to host

先确认板卡有电、当前 IP 正确，电脑和板卡之间网络可达。在 Windows PowerShell 用 `Test-NetConnection 192.168.31.200 -Port 22` 对比 Windows 与 WSL 的连接结果，地址换成板卡当前 IP。如果两边都不通，先从路由器的设备列表或板端控制台确认地址。网络恢复后重新执行 repair，成功后再 build。

如果 Windows 能通过 MobaXterm 登录而 WSL 无法访问，可通过 SFTP 或 U 盘离线补采。

1. 把 [export-ppnc.sh](../scripts/export-ppnc.sh) 复制到板端用户主目录。在板端执行 `sh ~/export-ppnc.sh`。脚本会在用户主目录新建一个独立目录，复制 PPNC 的依赖及板卡信息，无需 sudo。
2. 将脚本输出的整个目录复制到电脑，例如放入 Windows 的 C:\Temp。保持其中的 board.txt 和库文件名不变。
3. 在 WSL 执行 `./bin/edgeboard sdk repair --from-dir /mnt/c/Temp/edgeboard-ppnc.XXXXXX`，替换为实际目录名。成功后继续构建。

## 离线导入

复制本仓库代码和导出的压缩包。使用相同的 x86_64 Ubuntu 24.04 基础环境，确保有 Python 3.12 和常规 Linux 系统运行库。导入会执行包内编译器，**仅导入可信包**。清单用于发现内容损坏，不验证发布者身份。

```bash
./bin/edgeboard sdk import /path/to/edgeboard-sdk-w23.08.3-linux-x86_64.tar.xz
./bin/edgeboard sdk list
./bin/edgeboard doctor
./bin/edgeboard build examples/hello -j 4
```

导入会校验归档路径、文件哈希和链接，在临时目录试编译 hello。成功后才激活。若导入失败，原 SDK 仍然有效。构建产物位于 `examples/hello/build-arm64/w23.08.3/hello`。

## 接入自己的项目

默认构建 Release 版本。使用 `edgeboard build /path/to/MyCar --debug` 可在 `build-arm64/<名称>-debug` 单独生成带调试符号的产物，保留发布版及其编译缓存。使用相同 SDK 的调试版时，请确保工程没有强制启用 -O3 或剥离符号。

```bash
edgeboard sdk use w23.08.3
edgeboard --sdk w23.08.3 build /path/to/MyCar -D CMAKE_BUILD_TYPE=Release
edgeboard check /path/to/MyCar/build-arm64/w23.08.3/icar
```

已有工程可沿用 find_package 和 pkg-config。请将 -mcpu=native 放到 if(NOT CMAKE_CROSSCOMPILING) 内，移除硬编码的主机依赖路径。不同 SDK 分别构建到 `build-arm64/<名称>`，建议加入工程 .gitignore。若同名 SDK 被移除重建，请清理对应构建缓存。删除一个本地版本用 `edgeboard sdk remove 旧名称 --yes`。

新工程可参考 [视觉示例](../examples/vision) 和 [依赖示例](../examples/components)，按需选择组件。

```cmake
find_package(EdgeBoard CONFIG REQUIRED COMPONENTS OpenCV Serial PPNC ONNX)
target_link_libraries(icar PRIVATE EdgeBoard::OpenCV EdgeBoard::Serial
                                   EdgeBoard::PPNC EdgeBoard::ONNX)
```

通过 CLI 调用 CMake 才会自动设置目标 pkg-config 路径。构建结束检查 ELF 架构、加载器、直接动态库和常见运行库符号版本。自定义库目录、用户自己的共享库、插件和运行时动态加载的模型需另行确认。

## 板端验收与 RunACCM2025

2026-12-25 实机记录（工具 549d00d，应用 9bb8e7a）：

| 检查 | 结果 |
|---|---|
| 交叉编译版 icar 的 `ldd -r` | 未报告缺库或未解析符号。PPNC、ONNX Runtime、libserial、OpenCV 和 /usr/lib/libPVROCL.so 均已解析 |
| hello | 输出 Hello, EdgeBoard! |
| vision | OpenCV 3.4.8，白色像素转灰度得到 255 |
| components | 设备认证成功，ONNX Runtime 1.13.1，PPNCPredictor 类型大小 104 字节 |

随后在同一块板上使用 RunACCM2025 ed6cb5d 的独立单帧工具，载入 yolov3_mobilenet_v1 模型及电脑交叉链接的 nms.tar.so，完成 PPNC、ONNX Runtime 和 NMS 推理。320×240 纯灰图返回 0 个目标。模型初始化后的首次推理耗时 265.786 ms。该结果仅验证调用流程，未测真实图片精度或稳定帧率。两次检查均未启动 icar、采集相机图像或收发串口数据。

部署和运行分开。先用不会控制车辆的 hello 验证，再用 vision 检查 OpenCV。

```bash
board=edgeboard@192.168.31.200
edgeboard deploy examples/hello/build-arm64/w23.08.3/hello --host "$board"
edgeboard run hello --host "$board"
edgeboard build examples/vision
edgeboard deploy examples/vision/build-arm64/w23.08.3/vision --host "$board"
edgeboard run vision --host "$board"
edgeboard doctor --require glib-2.0 ppnc onnx libserial
edgeboard build examples/components
```

预期 hello 打印 Hello, EdgeBoard!，vision 打印 gray=255。components 验证头文件及部分库初始化，不打开串口，也不运行 NNA 推理。部署默认写入板端用户目录下 edgeboard/build/，同名文件将被更新。仅在显式调用 run 时启动。

以下命令仅适用于另行取得的 RunACCM2025 源码和模型。对于已适配 ICAR_PREBUILT_NMS 的 RunACCM2025，使用实际模型目录里的 nms.tar 生成对应的 nms.tar.so。若板端已有相同模型对应的库，可直接沿用。

```bash
edgeboard build ../RunACCM2025 -j 4
edgeboard model prepare ../RunACCM2025/model/yolov3_mobilenet_v1
edgeboard deploy ../RunACCM2025/model/yolov3_mobilenet_v1/nms.tar.so \
  --host "$board" --dir edgeboard/model/yolov3_mobilenet_v1
edgeboard deploy ../RunACCM2025/build-arm64/w23.08.3/icar --host "$board"
```

部署只传指定文件。请在板端 edgeboard/ 下另备 param/、model/、image/，保持与 build/ 同级。核对配置、模型和设备名后再手动启动。使用同一张固定图片对比原生版和交叉编译版的类别、框和置信度，最后再连接车控设备。

## 开发测试

```bash
python3 -m unittest discover -s tests -v
# 另需 Ubuntu 的 g++-aarch64-linux-gnu、qemu-user 以及主机构建工具
python3 tests/cross_smoke.py
```

第一个命令验证管理流程、归档、rsync、模型错误处理和版本解析。第二个命令使用 Ubuntu 交叉工具链和模拟的 sysroot 布局验证 CMake 构建、ELF 检查和 QEMU 输出。已在同一 WSL2 实例的全新 SDK 目录离线导入并重编完整工程。独立虚拟机仍待验证，可在未安装交叉编译器的虚拟机断网执行离线导入步骤。
