# 第三方依赖与分发说明

[项目许可](LICENSE)仅覆盖本仓库原创材料。下表列出构建、测试或运行时会接触的主要外部组件。源码仓库不随附这些组件的安装包、模型、固件或板端库。表中的版本来自本次验证环境，不代表所有镜像均相同。

| 环节 | 组件 | 来源与许可核对入口 |
| --- | --- | --- |
| 命令行 | Python 3.12+ 标准库 | [Python 许可](https://docs.python.org/3/license.html) |
| 主机构建 | CMake、Ninja、pkg-config（实测为 pkgconf） | [CMake](https://cmake.org/licensing/)、[Ninja](https://github.com/ninja-build/ninja/blob/master/COPYING)、[pkgconf](https://github.com/pkgconf/pkgconf/blob/master/COPYING) |
| 连接与采集 | OpenSSH、rsync | [OpenSSH](https://www.openssh.com/), [rsync](https://rsync.samba.org/)，以及发行版附带的 copyright 文件 |
| 交叉工具链 | Linaro GCC 7.5.0、GNU Binutils、libstdc++ 等 | [Arm 历史归档](https://developer.arm.com/Downloads/-/Legacy%20Linaro%20GNU%20Toolchains)、[GCC 运行库例外说明](https://www.gnu.org/licenses/gcc-exception-3.1.html)，逐项查看所用工具链内的许可文本 |
| 系统和视觉 | glibc 2.27、GLib 2.56.4、OpenCV 3.4.8、libserial 1.0.0 | 目标系统软件包记录、[OpenCV 3.4.8](https://github.com/opencv/opencv/blob/3.4.8/LICENSE)、[LibSerial](https://github.com/crayzeewulf/libserial) |
| 推理 | ONNX Runtime 1.13.1、PPNC 2.0.0、板端认证库、PowerVR 驱动 | [ONNX Runtime 1.13.1](https://github.com/microsoft/onnxruntime/blob/v1.13.1/LICENSE) 和实际镜像、板卡及厂商 SDK 的许可文件 |
| 自动化测试 | GitHub Actions checkout、QEMU 用户态模拟器、Ubuntu 交叉软件包 | [checkout](https://github.com/actions/checkout/blob/main/LICENSE)、[QEMU](https://www.qemu.org/docs/master/about/license.html) |

## 为什么源码包和 SDK 包的许可范围不同

- **克隆仓库**得到本项目的工具和示例。首次创建 SDK 时使用自行取得的工具链和板卡文件。
- **执行 sdk create / export** 会复制整个工具链、CMake 模块和部分主机运行库，以及板端头文件、库、配置文件等。实际采集路径见 [collect.py](edgeboard/collect.py)，具体文件见生成的 manifest.json。清单记录内容和校验值，不代表已取得分发许可。
- **转交或发布导出包之前**，逐项确认复制、分发、附带许可及提供对应源码等要求。发行版可查原系统的 `/usr/share/doc/<软件包>/copyright`。自行安装到 /usr/local 或 /opt 的组件还要查看安装包或厂商协议。没有确认授权的厂商库请勿随包发布，优先让接收者从自己的板卡生成 SDK。非商业用途本身不授予第三方分发权。
- **用户工程和模型**由其权利人决定授权。RunACCM2025 仅作为独立验证工程出现，本仓库不包含其算法、模型或应用部署包。

EdgeBoard、PPNC 等名称仅用于描述兼容性。本项目由社区独立维护。
