# 第三方组件

项目源码的许可见 [LICENSE](LICENSE)。Windows 发行 ZIP 中的 Python 运行时和相关库保留随各项目提供的许可文本。

| 随 EXE 分发的组件 | 版本 | 许可文件目录 |
| --- | --- | --- |
| CPython 与 Tcl/Tk | Python 3.12.10 | licenses/python |
| NumPy | 2.5.4 | licenses/numpy |
| Pillow | 13.0.0 | licenses/pillow |
| fontTools | 4.67.0 | licenses/fonttools |
| PyInstaller 启动器与运行时钩子 | 6.22.3 | licenses/pyinstaller |

NumPy 的发行包还包含 OpenBLAS 等组件，其说明和来源收录在 licenses/numpy 中。运行时依赖的版本锁定位于 requirements.txt，构建依赖位于 requirements-build.txt。

## 运行时外部程序

设置脚本从下列发布页获取外部程序，并使用其官方 SHA-256 校验值。转换时通过独立进程调用这两个程序。上游许可和源码随各自的发行版提供。

- **ass2bdnxml v1.10** 用于通过 libass 渲染 ASS / SSA。[二进制发布](https://github.com/Masaiki/ass2bdnxml/releases/tag/v1.10) · [对应源码与构建文件](https://github.com/Masaiki/ass2bdnxml/tree/v1.10)
- **FFmpeg ffprobe 9.1** 用于读取视频参数并验证输出。[Windows 构建发布](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) · [FFmpeg 正式版源码](https://github.com/FFmpeg/FFmpeg/tree/n9.1)
