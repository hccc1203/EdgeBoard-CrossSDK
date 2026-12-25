# 智能车起步工程 · 单行巡线

默认只需 C++17。运行程序会生成 320 像素宽的模拟灰度行，找出最长亮带，计算它相对于画面中心的横向偏差。左侧为负，右侧为正，丢线时不返回上一次偏差。程序不打开串口、不发送控制指令。

## 复制后直接编译

在仓库根目录执行。命令假定已按 [WSL 教程](../../docs/wsl.md) 创建并启用 w23.08.3，且目标目录尚不存在。

```bash
mkdir ~/MyCar
cp templates/smartcar/{CMakeLists.txt,main.cpp,lane.h,.gitignore} ~/MyCar/
cp LICENSE THIRD_PARTY_NOTICES.md ~/MyCar/
cd ~/MyCar
edgeboard build . -j 4
board=edgeboard@192.168.31.200
edgeboard deploy build-arm64/w23.08.3/smartcar --host "$board" --dir smartcar-demo
edgeboard run smartcar --host "$board" --dir smartcar-demo
```

板卡地址替换为自己的 IP。若 SDK 名称不同，将命令中路径的 w23.08.3 换成 `edgeboard sdk list` 中带星号的名称。预期输出：

```text
offset_px=-40
offset_px=0
offset_px=40
PASS: left, center, right, lost, overexposed
```

## 接入相机（可选）

需要板端 OpenCV 开发库。编译选项保存在 CMake 缓存中，需要关闭时显式设置 OFF。启用后不带参数运行仍然只执行自检。

```bash
edgeboard build . -D SMARTCAR_CAMERA=ON -j 4
edgeboard deploy build-arm64/w23.08.3/smartcar --host "$board" --dir smartcar-demo
ssh "$board" 'ls -l /dev/v4l/by-id/ /dev/video*'
ssh "$board" 'cd smartcar-demo && ./smartcar --camera /dev/video0'
```

按上一步的实际设备名替换 /dev/video0。程序读取 100 帧并退出，默认在画面高度 75% 处取一行，输出偏差或 lost。使用白线、暗色背景，在 [lane.h](lane.h) 调节亮度阈值和最短线宽。这个示例只演示视觉输入与误差计算，未做闭环控制。

复制和分享模板时保留仓库根目录的 LICENSE 与 THIRD_PARTY_NOTICES.md。
