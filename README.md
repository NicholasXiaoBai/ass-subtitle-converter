# ASS Subtitle Converter · 字幕转换工具

简体中文 · [English](README.en.md)

在 Windows 本机渲染 ASS / SSA 字幕，导出单文件 SUP（PGS）或 VobSub（IDX + SUB）。适合希望在兼容的播放器里保留字幕排版、颜色、矢量图形和片头动画的场景。

![批量转换界面](docs/screenshot.png)

## 功能

- 拖入多个字幕文件或文件夹，批量转换。文件夹导入读取当前这一层。
- 默认将产物写到各字幕的源目录，也可以手动指定一个统一的输出目录。
- 按指定帧率采样，默认 50 fps。自动读取同名视频的分辨率和片长，或按 ASS 的 PlayRes 设置画布。也可以指定尺寸及额外字体文件夹。
- SUP 保留较多颜色和透明度。VobSub 在每张位图可用的四种颜色和透明度组合内，对片头和正文逐帧分配颜色。
- 现代 Windows 风格界面，左侧可切换转换队列与转换记录。

## 与常见 ASS → SUP 工具的对比

| 工具 | ASS 渲染与主要输出 | 适合的工作流 |
| --- | --- | --- |
| **本项目** | 通过 ass2bdnxml 调用 libass，输出 SUP（PGS）和 VobSub（IDX + SUB） | Windows 批量转换。文件与文件夹拖拽、匹配同名视频参数、默认分别写回源目录 |
| **Subtitle Edit** | 通用字幕编辑器，可导出 Blu-ray SUP、VobSub 和 BDN XML。其图像导出支持部分 ASS 标签，文档说明会跳过矢量绘图及 move、t、clip 等标签 | 同一个应用里编辑、同步、OCR 并导出字幕。[图像导出文档](https://subtitleedit.github.io/subtitleedit/features/file.html#assa-override-tags) |
| **ass2bdnxml（Masaiki）** | libass 逐帧渲染 ASS/SSA，输出 SUP 或 BDN XML + PNG | 用命令行指定采样参数、写脚本，以及给其它编码工具提供中间文件。[项目文档](https://github.com/Masaiki/ass2bdnxml) |
| **ass2bdnxml + SUPer** | 先将 ASS 渲染成 BDN XML + PNG，再由 SUPer 输出 SUP 或 PES + MUI | Blu-ray 制作，可调色彩量化、压缩和显示缓冲。[SUPer 文档](https://github.com/cubicibo/SUPer#input-and-output-formats) |
| **Spp2Pgs** | Windows 命令行使用源自 xy-VSFilter 的 xy-VSSppf 渲染，输出 PGS SUP | 使用 VSFilter 渲染体系工作，或通过 CLR 库集成。[项目文档](https://github.com/subelf/Spp2Pgs) |
| **easySUP** | AviSynth、VSFilter 和 avs2bdnxml 等工具的图形前端，支持 Blu-ray SUP、DVD SUB 和 BDN XML + PNG | 使用 AviSynth / VSFilter 与旧有光盘制作工具的流程。[功能与版本记录](https://www.videohelp.com/software/easySUP) |

以上按各项目公开文档对照功能与工作流。本项目直接使用 ass2bdnxml 作为渲染引擎，主要补上批量桌面操作、同名视频参数读取、VobSub 逐帧配色和输出回读。

### 同一示例对照

用仓库里的 [demo.ass](examples/demo.ass)，以 1280×720、50 fps 渲染。直接使用 ass2bdnxml v1.10 与使用本项目均得到 75 个可见 PGS 画面，显示起始时间逐个相同。上游直出在这份示例有 9 处清屏指令与可见画面同时间戳。本项目在封装时去掉了这类冲突，并在最后一条字幕结束的 3.800 秒清屏。

## 下载与使用

1. 从 [GitHub Releases](../../releases) 下载 **ASSSubtitleConverter-v0.1.0-windows-x64.zip** 并解压。
2. 首次运行 **Setup-Tools.cmd**。脚本复用 PATH 中的组件，并从上游 GitHub Release 下载、校验缺少的组件。下载的组件放在解压目录的 bin 文件夹中。
3. 打开 **ASSSubtitleConverter.exe**，拖入字幕，选择输出格式并点「开始转换」。转换在本机进行。

可以先拖入压缩包里的 demo.ass 试转。设备支持 PGS 时，直接加载生成的 SUP。播放 VobSub 时，把同名的 IDX 和 SUB 放在一起并加载 IDX。

初次设置下载量取决于现有组件，Gyan 的 FFmpeg 9.1 Essentials ZIP 约 114 MiB。也可以把官方的 ass2bdnxml.exe 和 ffprobe.exe 手动放进程序旁边的 bin 文件夹，或将两者加入 PATH。[ass2bdnxml v1.10 发布页](https://github.com/Masaiki/ass2bdnxml/releases/tag/v1.10) · [FFmpeg 9.1 Windows 发布页](https://github.com/GyanD/codexffmpeg/releases/tag/9.1)

## 从源码运行及打包

在 Windows x64 上使用 Python 3.12。先执行 Setup-Tools.cmd 设置转换组件，再在仓库目录运行：

~~~powershell
python -m pip install -r requirements.txt
python gui.py
~~~

批量命令行示例：

~~~powershell
python converter.py -o "C:\Subtitles\output" --fps 50 --format both "episode-01.ass" "episode-02.ass"
~~~

构建公开发布版 EXE：

~~~powershell
python -m pip install -r requirements-build.txt
.\build.ps1
~~~

构建产物位于 dist。发布 ZIP 包含 EXE、组件设置脚本、示例与许可证。

## 兼容性

字幕采样率表示渲染的细分程度。播放器如果只跟随 25 fps 视频帧更新字幕，实际显示频率仍受视频帧率限制。ASS 引用的字体由本机或手动提供的字体目录加载。复杂颜色、淡出和边缘细节在 VobSub 中会被量化。

## 许可

本项目源码采用 GPL-3.0-or-later，具体条款见 [LICENSE](LICENSE)。运行时和外部转换组件的版本、来源以及许可说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
