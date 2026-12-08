"""Local ASS/SSA conversion for the GUI and the Windows command line."""

import argparse
from dataclasses import dataclass, replace
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import subprocess
import tempfile
from xml.etree import ElementTree as ET

from fontTools.ttLib import TTFont, TTLibError
from vobsub import Cue, encode_vobsub


TOOL_DIR = Path(__file__).resolve().parent
RATES = {
    "23.976": Fraction(24000, 1001), "24": Fraction(24), "25": Fraction(25),
    "29.97": Fraction(30000, 1001), "30": Fraction(30), "50": Fraction(50),
    "59.94": Fraction(60000, 1001), "60": Fraction(60),
}
VIDEO_TYPES = (".mp4", ".mkv", ".mov", ".m4v", ".ts", ".avi", ".webm")
FONT_TYPES = (".ttf", ".otf", ".ttc", ".otc")
SERIES_EPISODE = re.compile(r"Blake['’]s\s+7.*?\b(S\d{2}E\d{2})\b.*\bCHS-ENG\b", re.I)
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


@dataclass(frozen=True)
class Options:
    output: Path
    fps: str = "50"
    size: tuple[int, int] | None = None
    font_dir: Path | None = None
    sup: bool = True
    vobsub: bool = True


def run_program(args, cwd=None):
    result = subprocess.run(
        args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=NO_WINDOW, check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).decode("utf-8", errors="replace")
        message = "\n".join(detail.splitlines()[-8:]).strip()
        program = Path(args[0]).name
        raise RuntimeError(f"{program} 退出码 {result.returncode}" + (f"\n{message}" if message else ""))
    return result.stdout


def read_ass(path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def parse_size(value):
    size = re.fullmatch(r"\s*(\d+)[xX×*](\d+)\s*", value)
    if not size:
        raise ValueError("尺寸格式应为 1920x1080，或留空以自动选择。")
    width, height = map(int, size.groups())
    if not 8 <= width <= 4095 or not 8 <= height <= 4095:
        raise ValueError("宽和高需要在 8 到 4095 之间。")
    return width, height


def media_info(source, ffprobe):
    folders = [source.parent]
    if source.parent.name.lower() in {"字幕备份", "字幕", "subs", "subtitles"}:
        folders.append(source.parent.parent)
    for folder in folders:
        for suffix in VIDEO_TYPES:
            candidate = folder / (source.stem + suffix)
            if candidate.is_file():
                info = json.loads(run_program([
                    ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height,duration:format=duration",
                    "-of", "json", "-i", str(candidate),
                ]))
                if not info.get("streams"):
                    continue
                stream = info["streams"][0]
                duration = stream.get("duration") or info.get("format", {}).get("duration")
                seconds = Fraction(duration) if duration not in (None, "N/A") else None
                return candidate, (stream["width"], stream["height"]), seconds
    return None, None, None


def choose_size(ass, options, media_size):
    if options.size:
        return options.size
    if media_size:
        return media_size
    width = re.search(r"(?im)^PlayResX:\s*(\d+)", ass)
    height = re.search(r"(?im)^PlayResY:\s*(\d+)", ass)
    if width and height:
        return parse_size(f"{width[1]}x{height[1]}")
    raise ValueError("未找到同名视频，ASS 也缺少完整的 PlayRes，请填写输出尺寸。")


def referenced_fonts(ass):
    fonts = {
        style.split(",", 2)[1].strip().casefold()
        for style in re.findall(r"(?im)^Style:\s*(.*?,.*)$", ass)
    }
    fonts.update(name.strip().casefold() for name in re.findall(r"\\fn([^\\}\r\n]+)", ass))
    return fonts


def copy_font(source, target, wanted):
    shutil.copyfile(source, target)
    if target.suffix not in (".ttf", ".otf"):
        return
    # Some old Chinese fonts store GBK bytes in a padded legacy name record.
    # Add a Unicode alias only when it decodes to a font requested by this ASS.
    try:
        with TTFont(target) as font:
            names = font["name"]
            if names is None:
                return
            old = names.getName(1, 3, 3, 2052)
            if not old or not isinstance(old.string, bytes) or any(old.string[::2]):
                return
            try:
                family = old.string[1::2].decode("gbk")
            except UnicodeDecodeError:
                return
            if family.casefold() not in wanted:
                return
            for name_id in (1, 4, 16):
                names.setName(family, name_id, 3, 1, 2052)
            font.save(target)
    except (TTLibError, KeyError):
        # Preserve the copied font so libass can handle faces it recognizes.
        pass


def matches_font(path, wanted):
    if path.stem.casefold() in wanted:
        return True
    if path.suffix.lower() not in (".ttf", ".otf"):
        return False
    try:
        with TTFont(path, lazy=True) as font:
            names = font.get("name")
            if names is None:
                return False
            return any(
                name.nameID in (1, 4, 6, 16)
                and name.toUnicode(errors="replace").strip().casefold() in wanted
                for name in names.names
            )
    except (TTLibError, UnicodeError):
        return False


def local_fonts(ass, destination, provided):
    names = referenced_fonts(ass)
    bases = [Path.home() / "AppData" / "Local"]
    if os.environ.get("LOCALAPPDATA"):
        bases.insert(0, Path(os.environ["LOCALAPPDATA"]))
    folders = dict.fromkeys(base / "Microsoft" / "Windows" / "Fonts" for base in bases)
    paths = [
        p for folder in folders if folder.is_dir() for p in folder.iterdir()
        if p.is_file() and matches_font(p, names)
    ]
    if provided:
        if not provided.is_dir():
            raise ValueError(f"找不到字体文件夹：{provided}")
        paths.extend(p for p in sorted(provided.iterdir()) if p.is_file())
    fonts = list(dict.fromkeys(p for p in paths if p.suffix.lower() in FONT_TYPES))
    destination.mkdir()
    for i, path in enumerate(fonts, 1):
        copy_font(path, destination / f"font-{i:03}{path.suffix.lower()}", names)
    return len(fonts)


def timecode_pts(timecode, rate):
    hour, minute, second, frame = map(int, timecode.split(":"))
    frames_per_second = round(rate)
    if not 0 <= frame < frames_per_second:
        raise ValueError(f"时间码异常：{timecode}")
    frame_number = ((hour * 60 + minute) * 60 + second) * frames_per_second + frame
    return round(frame_number * 90000 / rate)


def read_cues(xml, rate, width, height):
    cues = []
    tree = ET.parse(xml)
    for event in tree.findall("./Events/Event"):
        graphics = event.findall("Graphic")
        if len(graphics) != 1:
            raise ValueError("BDN 逐帧渲染输出的位图数量异常。")
        graphic = graphics[0]
        x, y, w, h = (int(graphic.get(key)) for key in ("X", "Y", "Width", "Height"))
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
            raise ValueError("渲染出的字幕位图超出了视频画布。")
        start = timecode_pts(event.get("InTC"), rate)
        stop = timecode_pts(event.get("OutTC"), rate)
        if stop <= start or (cues and start <= cues[-1].start_pts):
            raise ValueError("逐帧字幕的时间码异常。")
        if cues and start < cues[-1].stop_pts:
            # ass2bdnxml can overstate the previous frame's end at a short fade-out.
            # These are full compositions, so a new frame replaces the old one.
            cues[-1] = replace(cues[-1], stop_pts=start)
        cues.append(Cue(start, stop, xml.parent / graphic.text, x, y, w, h))
    if not cues:
        raise ValueError("字幕没有可渲染的图像。")
    return cues


def normalize_sup(source, destination, cues):
    """Write each visible composition once and clear it only when nothing replaces it."""
    data = source.read_bytes()
    groups = []
    offset = begin = 0
    composition = None
    while offset < len(data):
        if offset + 13 > len(data):
            raise ValueError("PGS 包头不完整。")
        magic, pts, _, kind, size = struct.unpack_from(">2sIIBH", data, offset)
        end = offset + 13 + size
        if magic != b"PG" or end > len(data):
            raise ValueError("PGS 段的数据不完整。")
        if kind == 0x16:
            if composition is not None or size < 11:
                raise ValueError("PGS 显示帧不完整。")
            composition = (pts, data[offset + 23], data[offset + 13:offset + 24])
        if kind == 0x80:
            if composition is None or size:
                raise ValueError("PGS 显示帧结束段异常。")
            if composition[1]:
                groups.append((begin, end, composition[0], composition[2]))
            begin = end
            composition = None
        offset = end
    if (begin != len(data) or len(groups) != len(cues)
            or any(abs(group[2] - cue.start_pts) > 1 for group, cue in zip(groups, cues))):
        raise ValueError("PGS 的画面时间码与逐帧渲染不一致。")

    def write_clear(output, end_pts, composition_header):
        composition_number = (int.from_bytes(composition_header[5:7], "big") + 1) & 0xffff
        payload = composition_header[:5] + composition_number.to_bytes(2, "big") + bytes(4)
        output.write(struct.pack(">2sIIBH", b"PG", end_pts, end_pts, 0x16, len(payload)))
        output.write(payload)
        output.write(struct.pack(">2sIIBH", b"PG", end_pts, end_pts, 0x80, 0))

    with destination.open("wb") as output:
        for index, ((left, right, _, header), cue) in enumerate(zip(groups, cues)):
            output.write(memoryview(data)[left:right])
            following = cues[index + 1] if index + 1 < len(cues) else None
            if following is None or cue.stop_pts < following.start_pts:
                write_clear(output, cue.stop_pts, header)



def verify_output(path, ffprobe, width, height, expected_count=None):
    info = json.loads(run_program([
        ffprobe, "-v", "error", "-select_streams", "s:0", "-count_packets",
        "-show_entries", "stream=codec_name,width,height,nb_read_packets", "-of", "json", "-i", str(path),
    ]))
    stream = (info.get("streams") or [{}])[0]
    codec = "hdmv_pgs_subtitle" if expected_count is None else "dvd_subtitle"
    count = int(stream.get("nb_read_packets", 0))
    if stream.get("codec_name") != codec or (stream.get("width"), stream.get("height")) != (width, height):
        raise ValueError(f"回读字幕的格式或画布不符：{path.suffix}")
    if not count or (expected_count is not None and count != expected_count):
        raise ValueError(f"回读字幕的图像包数量不符：{path.suffix}")


def publish(bundle):
    written = []
    try:
        for source, target in bundle:
            with target.open("xb") as copy:
                written.append(target)
                with source.open("rb") as original:
                    shutil.copyfileobj(original, copy)
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return written


def find_engine(filename):
    roots = (Path(sys.executable).resolve().parent, TOOL_DIR) if getattr(sys, "frozen", False) else (TOOL_DIR,)
    for root in roots:
        candidate = root / "bin" / filename
        if candidate.is_file():
            return str(candidate)
    return shutil.which(filename)


def convert(source, options, log):
    renderer = find_engine("ass2bdnxml.exe")
    ffprobe = find_engine("ffprobe.exe")
    missing = [name for name, path in (("ass2bdnxml", renderer), ("ffprobe", ffprobe)) if not path]
    if missing:
        raise RuntimeError(f"缺少 {', '.join(missing)}。请双击程序旁的 Setup-Tools.cmd 安装转换组件。")
    if not options.sup and not options.vobsub:
        raise ValueError("请选择 SUP 或 IDX/SUB 输出。")

    episode = SERIES_EPISODE.search(source.stem)
    stem = f"Blakes7_{episode[1].upper()}_CHS-ENG" if episode else source.stem
    name = f"{stem}_{options.fps}fps"
    extensions = ([".sup"] if options.sup else []) + ([".sub", ".idx"] if options.vobsub else [])
    targets = [options.output / (name + extension) for extension in extensions]
    existing = next((p for p in targets if p.exists()), None)
    if existing:
        raise FileExistsError(f"输出已存在：{existing.name}。请更换输出文件夹。")

    ass = read_ass(source)
    video, video_size, seconds = media_info(source, ffprobe)
    width, height = choose_size(ass, options, video_size)
    setting = f"{width}×{height}，{options.fps} fps 采样"
    log(f"开始 {source.name} · {setting}" + (" · 已匹配视频" if video else " · 无同名视频"))
    with tempfile.TemporaryDirectory(prefix="local-ass-bitmap-") as folder:
        temp = Path(folder)
        (temp / "input.ass").write_text(ass, encoding="utf-8")
        (temp / "bdn").mkdir()
        font_count = local_fonts(ass, temp / "fonts", options.font_dir)
        if font_count:
            log(f"加载 {font_count} 个额外字体文件")
        render = [renderer, "-v", f"{width}*{height}", "-f", options.fps,
                  "--font-dir", "fonts", "-b", "0", "-p", "1", "-o", "bdn/render.xml"]
        if seconds and seconds > 0:
            render.extend(("-c", str(math.ceil(seconds * RATES[options.fps]))))
        if options.sup:
            render.extend(("-o", "render.sup"))
        run_program(render + ["input.ass"], cwd=temp)
        cues = read_cues(temp / "bdn" / "render.xml", RATES[options.fps], width, height)
        log(f"已渲染 {len(cues)} 张字幕图像，开始封装与回读验证")

        if options.sup:
            normalize_sup(temp / "render.sup", temp / "output.sup", cues)
            verify_output(temp / "output.sup", ffprobe, width, height)
            log("SUP 已通过回读")
        if options.vobsub:
            encode_vobsub(temp / "output", cues, width, height, bool(episode), log)
            verify_output(temp / "output.idx", ffprobe, width, height, len(cues))
            log("IDX/SUB 已通过回读")
        options.output.mkdir(parents=True, exist_ok=True)
        results = publish(zip([temp / ("output" + e) for e in extensions], targets))
    log(f"完成 {name}")
    return results


def main():
    parser = argparse.ArgumentParser(description="ASS/SSA 转单文件 SUP，或校色后的 VobSub IDX/SUB。")
    parser.add_argument("inputs", nargs="+", type=Path, metavar="ASS")
    parser.add_argument("-o", "--output", type=Path, required=True, help="输出文件夹")
    parser.add_argument("--fps", choices=RATES, default="50", help="字幕采样帧率")
    parser.add_argument("--size", type=parse_size, help="输出画布，例如 1920x1080")
    parser.add_argument("--fonts", type=Path, help="额外字体文件夹")
    parser.add_argument("--format", choices=("both", "sup", "vobsub"), default="both")
    args = parser.parse_args()
    options = Options(args.output, args.fps, args.size, args.fonts, args.format != "vobsub", args.format != "sup")
    failed = 0
    for path in args.inputs:
        try:
            convert(path, options, lambda message: print(message, flush=True))
        except Exception as error:
            failed += 1
            print(f"失败 {path.name}\n{error}", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
