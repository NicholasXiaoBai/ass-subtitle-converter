# ASS Subtitle Converter

[简体中文](README.md) · English

Render ASS and SSA subtitles locally on Windows and export either a standalone PGS SUP file or a VobSub IDX/SUB pair. Bitmap output can retain subtitle layout, colors, vector drawings, and sampled animation in compatible players.

![Batch conversion window](docs/screenshot.png)

## Features

- Drop several subtitle files or folders into the queue. Folder import reads one directory level.
- Save results beside each source subtitle by default, or choose a shared output directory.
- Sample at 50 fps by default. The app reads the dimensions and duration of a matching video, or takes the canvas size from ASS PlayRes. You can set the canvas and supply an additional fonts folder.
- Export PGS for a wider color and opacity range, or VobSub with per-image palette and opacity selection within its four pixel values.
- Use the Windows desktop queue and conversion log, or run the command-line converter from source.

## Comparison with common ASS-to-SUP workflows

| Tool | ASS rendering and main outputs | Typical use |
| --- | --- | --- |
| **ASS Subtitle Converter** | libass through ass2bdnxml, with SUP (PGS) and VobSub (IDX/SUB) export | Windows drag-and-drop batch conversion with matching video metadata and output beside each source |
| **Subtitle Edit** | General-purpose editor with Blu-ray SUP, VobSub, and BDN XML export. Its image export handles a subset of ASS tags. The documentation lists vector drawings, move, t, and clip among features it skips | Edit, synchronize, OCR, and export subtitles in a single application. [Image export documentation](https://subtitleedit.github.io/subtitleedit/features/file.html#assa-override-tags) |
| **ass2bdnxml (Masaiki)** | Frame-by-frame libass rendering from ASS/SSA to SUP or BDN XML plus PNG | Control renderer options from a terminal, incorporate the renderer in scripts, or produce intermediate images. [Project documentation](https://github.com/Masaiki/ass2bdnxml) |
| **ass2bdnxml + SUPer** | Render ASS to BDN XML plus PNG, then encode SUP or PES plus MUI with SUPer | Blu-ray authoring with controls for quantization, compression, and display buffering. [SUPer documentation](https://github.com/cubicibo/SUPer#input-and-output-formats) |
| **Spp2Pgs** | Windows command line with xy-VSSppf, derived from xy-VSFilter, and PGS SUP output | Use the VSFilter rendering family or integrate the CLR library. [Project documentation](https://github.com/subelf/Spp2Pgs) |
| **easySUP** | Desktop front end for AviSynth, VSFilter, and avs2bdnxml among other tools. Outputs Blu-ray SUP, DVD SUB, and BDN XML plus PNG | Work with existing AviSynth/VSFilter and disc authoring setups. [Features and release history](https://www.videohelp.com/software/easySUP) |

The table compares documented capabilities and workflows. This project uses ass2bdnxml as its rendering engine and adds a batch desktop workflow, matching video metadata, per-image VobSub palettes, and output read-back checks.

### Same-input check

With [demo.ass](examples/demo.ass) at 1280×720 and 50 fps, direct ass2bdnxml v1.10 output and this app both yield 75 visible PGS compositions with identical start timestamps. In this sample, the direct output has nine timestamps shared by a visible composition and a clear command. The app removes those collisions when writing SUP and clears the last subtitle at its 3.800 s end time.

## Download and use

1. Download **ASSSubtitleConverter-v0.1.0-windows-x64.zip** from [GitHub Releases](../../releases) and extract it.
2. Run **Setup-Tools.cmd** once. It reuses tools already on PATH, downloads missing ones from their upstream GitHub releases, and checks the hashes of downloaded archives. It puts the downloaded executables in the local bin folder.
3. Open **ASSSubtitleConverter.exe**, add subtitles, select the output format, and start conversion. Rendering runs locally.

Try the included demo.ass first. Load SUP directly in a player that supports PGS. For VobSub, keep the matching IDX and SUB together and open the IDX.

The first-time download depends on the tools already installed. The Gyan FFmpeg 9.1 Essentials ZIP is about 114 MiB. You can also place ass2bdnxml.exe and ffprobe.exe in the app's bin folder or add both tools to PATH. [ass2bdnxml v1.10 release](https://github.com/Masaiki/ass2bdnxml/releases/tag/v1.10) · [Gyan FFmpeg 9.1 release](https://github.com/GyanD/codexffmpeg/releases/tag/9.1)

## Run from source and build

Use Python 3.12 on Windows x64. Run Setup-Tools.cmd to configure the rendering tools, then run these commands from the repository root.

~~~powershell
python -m pip install -r requirements.txt
python gui.py
~~~

For command-line batch conversion, use:

~~~powershell
python converter.py -o "C:\Subtitles\output" --fps 50 --format both "episode-01.ass" "episode-02.ass"
~~~

For the public Windows executable, use:

~~~powershell
python -m pip install -r requirements-build.txt
.\build.ps1
~~~

The executable is written to dist. The release ZIP includes the executable, tool setup scripts, an example subtitle, and license notices.

## Compatibility

The sample rate sets how often the subtitle renderer can produce a new image. Playback still depends on the video's frame rate and how the player refreshes subtitles. The renderer uses installed fonts and any additional font folder you provide. VobSub quantization can affect detailed colors, fades, and edges.

## License

The source code is licensed under GPL-3.0-or-later. See [LICENSE](LICENSE). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the components, versions, and upstream sources.
