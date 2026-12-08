"""Encode indexed libass renderings as DVD subtitle packets and a VobSub index."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import struct

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class Cue:
    start_pts: int
    stop_pts: int
    graphic: Path
    x: int
    y: int
    width: int
    height: int


BLAKES7_COLORS = (
    (0, 0, 0), (255, 255, 255), (201, 154, 72), (220, 233, 219),
    (152, 33, 25), (246, 229, 222), (168, 66, 71), (243, 217, 216),
    (227, 205, 194), (166, 117, 49), (67, 61, 65), (241, 230, 216),
    (149, 149, 149), (90, 90, 90), (204, 204, 204), (42, 41, 43),
)

# BDSup2Sub's fixed VobSub MPEG-PS pack header, followed by one private-stream
# PES packet per 2048-byte sector. Each subtitle's first PES carries its PTS.
PACK_HEADER = bytes.fromhex("000001ba4402c48204a90189c3f8")
PRIVATE_STREAM = b"\0\0\1\xbd"
PADDING_STREAM = b"\0\0\1\xbe"
CANDIDATES = [(0, 0)] + [(i, a) for i in range(16) for a in range(1, 16)]
VISIBLE_IDS = np.arange(1, len(CANDIDATES))
WHITE_IDS = np.array([i for i, (color, _) in enumerate(CANDIDATES) if color == 1])
BAYER = np.array([[0]], dtype=np.int32)
for _ in range(3):
    BAYER = np.block([[4 * BAYER, 4 * BAYER + 2], [4 * BAYER + 3, 4 * BAYER + 1]])
BAYER = (BAYER + 0.5) / 64


def read_palette(image):
    if image.mode != "P":
        raise ValueError(f"BDN rendering must be indexed PNG, got {image.mode}")
    colors = np.zeros((256, 4), dtype=np.uint8)
    rgb = np.asarray(image.getpalette(), dtype=np.uint8).reshape(-1, 3)
    colors[: len(rgb), :3] = rgb
    colors[:, 3] = 255
    alpha = image.info.get("transparency", b"")
    if isinstance(alpha, bytes):
        colors[: len(alpha), 3] = np.frombuffer(alpha, dtype=np.uint8)
    else:
        colors[alpha, 3] = 0
    return colors


def automatic_palette(cues):
    """Keep white/black for dialogue and sample the other hues across the track."""
    occupied = np.zeros(32768, dtype=np.float64)
    files = list(dict.fromkeys(cue.graphic for cue in cues))
    step = max(1, len(files) // 350)
    for path in files[::step]:
        with Image.open(path) as image:
            colors = read_palette(image)
            counts = np.bincount(np.asarray(image)[::3, ::3].ravel(), minlength=256)
        rgb = colors[:, :3].astype(np.int32)
        useful = (counts > 0) & (colors[:, 3] >= 112) & (np.ptp(rgb, axis=1) >= 12)
        r, g, b = (rgb[useful] >> 3).T
        slots = (r << 10) | (g << 5) | b
        np.add.at(occupied, slots, np.sqrt(counts[useful]))
    slots = np.flatnonzero(occupied)
    if slots.size:
        rgb = np.column_stack(((slots >> 10) & 31, (slots >> 5) & 31, slots & 31))
        weights = np.clip(np.rint(np.sqrt(occupied[slots])), 1, 15).astype(np.int32)
        sample = np.repeat((rgb * 8 + 3).astype(np.uint8), weights, axis=0)
        image = Image.fromarray(sample[np.newaxis, :, :])
        clustered = image.quantize(colors=13, method=Image.Quantize.MEDIANCUT)
        colors = clustered.getpalette()
        selected = [tuple(colors[i * 3: i * 3 + 3]) for _, i in clustered.getcolors()]
    else:
        selected = []
    neutrals = [(shade,) * 3 for shade in (192, 128, 64, 224, 160, 96, 32)]
    palette = list(dict.fromkeys([(0, 0, 0), (255, 255, 255), *selected, *neutrals]))
    while len(palette) < 16:
        shade = len(palette) * 15
        palette.append((shade, shade, shade))
    return palette[:16]


def pale_watermark(cues, width, height):
    """The series opens on its watermark alone. Use its cropped bounds."""
    first = cues[0]
    if first.start_pts or first.stop_pts < 90000:
        return None
    if first.x + first.width > width / 4 or first.y + first.height > height / 4:
        return None
    with Image.open(first.graphic) as image:
        rgba = np.asarray(image.convert("RGBA"))
    present = rgba[rgba[:, :, 3] >= 12]
    if not present.size:
        return None
    white = (present[:, :3].min(axis=1) >= 245) & (present[:, 3] <= 85)
    if white.mean() < 0.95:
        return None
    return first.x, first.y, first.x + first.width, first.y + first.height


def displayed_values(rgb, alpha):
    # Match both light and dark backgrounds when approximating transparency.
    return np.concatenate((rgb * alpha + 64 * (1 - alpha),
                           rgb * alpha + 192 * (1 - alpha)), axis=1)


class PaletteMapper:
    def __init__(self, colors, watermark):
        self.watermark = watermark
        rgb = np.asarray(colors, dtype=np.float32)[[i for i, _ in CANDIDATES]]
        alpha = np.array([a for _, a in CANDIDATES], dtype=np.float32)[:, None] / 15
        self.values = displayed_values(rgb, alpha)

    def watermark_pixels(self, pixels, colors, cue):
        if self.watermark is None:
            return None
        x0, y0, x1, y1 = self.watermark
        left, top = max(x0 - cue.x, 0), max(y0 - cue.y, 0)
        right = min(x1 - cue.x, pixels.shape[1])
        bottom = min(y1 - cue.y, pixels.shape[0])
        if right <= left or bottom <= top:
            return None
        area = pixels[top:bottom, left:right]
        white = (colors[:, :3].min(axis=1) >= 245) & (colors[:, 3] > 0) & (colors[:, 3] <= 85)
        mask = white[area]
        if not np.any(mask):
            return None
        return slice(top, bottom), slice(left, right), area, mask

    def map(self, image, cue):
        pixels = np.asarray(image)
        colors = read_palette(image)
        counts = np.bincount(pixels.ravel(), minlength=256).astype(np.float32)
        watermark = self.watermark_pixels(pixels, colors, cue)
        if watermark:
            _, _, area, mask = watermark
            counts -= 0.7 * np.bincount(area[mask], minlength=256)

        visible = (counts > 0) & (colors[:, 3] > 0)
        weights = counts[visible]
        rgb = colors[visible, :3].astype(np.float32)
        alpha = colors[visible, 3:4].astype(np.float32) / 255
        error = np.square(displayed_values(rgb, alpha)[:, None] - self.values).sum(axis=2)

        def choose(other, candidates):
            baseline = error[:, other].min(axis=1)
            cost = np.minimum(error[:, candidates], baseline[:, None])
            return int(candidates[np.argmin((cost * weights[:, None]).sum(axis=0))])

        slots = [0]
        for slot in range(1, 4):
            candidates = WHITE_IDS if slot == 1 and watermark else VISIBLE_IDS
            slots.append(choose(slots, candidates))
        for slot in (1, 2, 3, 1, 2, 3):
            candidates = WHITE_IDS if slot == 1 and watermark else VISIBLE_IDS
            slots[slot] = choose(slots[:slot] + slots[slot + 1:], candidates)

        lookup = np.zeros(256, dtype=np.uint8)
        lookup[visible] = np.argmin(error[:, slots], axis=1)
        mapped = lookup[pixels]
        if watermark:
            rows, cols, area, mask = watermark
            self.mix_watermark(mapped, rows, cols, area, mask, colors, slots, cue)
        return mapped, [CANDIDATES[i] for i in slots]

    @staticmethod
    def mix_watermark(mapped, rows, cols, area, mask, colors, slots, cue):
        white_slots = sorted([(0, 0)] + [
            (CANDIDATES[choice][1], i)
            for i, choice in enumerate(slots)
            if CANDIDATES[choice][0] == 1
        ])
        opacity = colors[area, 3] * (15 / 255)
        row = np.arange(cue.y + rows.start, cue.y + rows.stop) % 8
        col = np.arange(cue.x + cols.start, cue.x + cols.stop) % 8
        pattern = BAYER[row[:, None], col[None, :]]
        assigned = np.full(area.shape, white_slots[-1][1], dtype=np.uint8)
        for (lower, low_slot), (upper, high_slot) in zip(white_slots, white_slots[1:]):
            if upper == lower:
                continue
            band = (opacity >= lower) & (opacity < upper)
            mix = np.where(pattern < (opacity - lower) / (upper - lower), high_slot, low_slot)
            assigned[band] = mix[band]
        mapped[rows, cols][mask] = assigned[mask]


def run_code(length, value):
    code = (length << 2) | value
    if length < 4:
        return (code,)
    if length < 16:
        return (code >> 4, code & 15)
    if length < 64:
        return (code >> 8, (code >> 4) & 15, code & 15)
    return (0, code >> 8, (code >> 4) & 15, code & 15)


@lru_cache(maxsize=8192)
def encoded_line(row):
    if not any(row):
        return b"\0\0"
    pixels = np.frombuffer(row, dtype=np.uint8)
    boundaries = np.flatnonzero(pixels[1:] != pixels[:-1]) + 1
    nibbles = bytearray()
    start = 0
    for end in boundaries.tolist():
        value = row[start]
        count = end - start
        while count > 255:
            nibbles.extend(run_code(255, value))
            count -= 255
        nibbles.extend(run_code(count, value))
        start = end
    tail = len(row) - start
    nibbles.extend(run_code(tail, row[start]) if tail <= 255 else (0, 0, 0, row[start]))
    if len(nibbles) & 1:
        nibbles.append(0)
    return bytes((a << 4) | b for a, b in zip(nibbles[::2], nibbles[1::2]))


def make_spu(pixels, choices, cue, canvas_height):
    x, y = cue.x, cue.y
    height, width = pixels.shape
    if height & 1:
        if y + height == canvas_height:
            y -= 1
            pixels = np.pad(pixels, ((1, 0), (0, 0)))
        else:
            pixels = np.pad(pixels, ((0, 1), (0, 0)))
        height += 1
    fields = [b"".join(encoded_line(row.tobytes()) for row in pixels[s::2]) for s in (0, 1)]
    control = 4 + sum(map(len, fields))
    stop = control + 24
    packet_size = stop + 6
    stop_delay = max(round((cue.stop_pts - cue.start_pts) / 1024), 1)
    if packet_size > 65535 or stop_delay > 65535:
        raise ValueError("DVD 字幕画面过大或持续时间过长。可输出 SUP，或尝试较小的输出尺寸。")
    palette = sum(color << (4 * slot) for slot, (color, _) in enumerate(choices))
    alpha = sum(level << (4 * slot) for slot, (_, level) in enumerate(choices))
    coordinates = ((x << 12) | (x + width - 1)).to_bytes(3, "big")
    coordinates += ((y << 12) | (y + height - 1)).to_bytes(3, "big")
    display = (struct.pack(">HHB", 0, stop, 1)
               + b"\x03" + struct.pack(">H", palette)
               + b"\x04" + struct.pack(">H", alpha)
               + b"\x05" + coordinates
               + b"\x06" + struct.pack(">HH", 4, 4 + len(fields[0])) + b"\xff")
    finish = struct.pack(">HH", stop_delay, stop) + b"\x02\xff"
    return struct.pack(">HH", packet_size, control) + b"".join(fields) + display + finish


def encode_pts(pts):
    return bytes((0x21 | ((pts >> 29) & 0x0e), (pts >> 22) & 0xff,
                  ((pts >> 14) & 0xfe) | 1, (pts >> 7) & 0xff, ((pts << 1) & 0xfe) | 1))


def write_sectors(output, pts, unit):
    header = b"\x81\x80\x05" + encode_pts(pts)
    data = memoryview(unit)
    while data:
        room = 2048 - len(PACK_HEADER) - 6 - len(header) - 1
        count = min(room, len(data))
        padding = room - count
        if 0 < padding < 6:
            header = header[:2] + bytes([header[2] + padding]) + header[3:] + b"\xff" * padding
            padding = 0
        body = header + b"\x20" + bytes(data[:count])
        sector = PACK_HEADER + PRIVATE_STREAM + struct.pack(">H", len(body)) + body
        if padding:
            sector += PADDING_STREAM + struct.pack(">H", padding - 6) + b"\xff" * (padding - 6)
        output.write(sector)
        data = data[count:]
        header = b"\x81\x00\x00"


def encode_vobsub(base, cues, width, height, is_blakes7, log):
    colors = BLAKES7_COLORS if is_blakes7 else automatic_palette(cues)
    watermark = pale_watermark(cues, width, height) if is_blakes7 else None
    quantizer = PaletteMapper(colors, watermark)
    palette = ", ".join(bytes(rgb).hex() for rgb in colors)
    with base.with_suffix(".sub").open("wb") as sub, base.with_suffix(".idx").open(
        "w", encoding="ascii", newline="\r\n"
    ) as idx:
        idx.write("# VobSub index file, v7 (do not modify this line!)\n")
        idx.write(f"size: {width}x{height}\n")
        idx.write(f"palette: {palette}\n")
        idx.write(f"langidx: 0\nid: {'zh' if is_blakes7 else 'xx'}, index: 0\n\n")
        for pos, cue in enumerate(cues, 1):
            with Image.open(cue.graphic) as graphic:
                pixels, slots = quantizer.map(graphic, cue)
            packet = make_spu(pixels, slots, cue, height)
            ms = round(cue.start_pts / 90)
            timestamp = f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}:{ms % 1000:03}"
            idx.write(f"timestamp: {timestamp}, filepos: {sub.tell():09x}\n")
            write_sectors(sub, cue.start_pts, packet)
            if pos % 400 == 0:
                log(f"VobSub 编码 {pos}/{len(cues)}")
