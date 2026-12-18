#!/usr/bin/env python3
"""Print text or an image on a NADAIIN D20 sticker printer over BLE.

    d20print.py text "Hello" [--size 48] [--density 1]
    d20print.py text --markup "[border]\n# WINNER\n[stars]" [--size 36]
    d20print.py image photo.png [--density 1]

Needs: pip install bleak pillow   (Pillow >= 10.1 for scalable default font)
Protocol notes: see PROTOCOL.md. Tested only on one D20, up to 600 rows per print.
"""
import argparse
import asyncio
import math
import sys

from PIL import Image, ImageDraw, ImageFont, ImageOps

HEAD_PX = 384                      # printable width in dots (48 mm at 8 dots/mm)
SERVICE_UUID = "0000af30-0000-1000-8000-00805f9b34fb"   # advertised service
CHAR_UUID = "0000ff02-0000-1000-8000-00805f9b34fb"      # write + notify
DONE_NOTIFY = bytes.fromhex("1c0f0c0d")                 # seen when a print finishes
CHUNK = 128                        # bytes per write-without-response
CHUNK_DELAY = 0.03                 # seconds; slower pacing made prints worse
WARN_ROWS = 600                    # longer prints are untested


def wrap_paragraph(para: str, font, probe, max_w: float, extra: float = 0) -> list[str]:
    """Word-wrap one paragraph; a word wider than the line is broken by characters."""
    lines, cur = [], ""
    for word in para.split(" "):
        while probe.textlength(word, font=font) + extra > max_w and len(word) > 1:
            cut = len(word) - 1
            while cut > 1 and probe.textlength(word[:cut], font=font) + extra > max_w:
                cut -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:cut])
            word = word[cut:]
        trial = f"{cur} {word}".strip() if cur else word
        if cur and probe.textlength(trial, font=font) + extra > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    lines.append(cur)
    return lines


def render_text(text: str, size: int, markup: bool = False) -> Image.Image:
    """Render text, word-wrapped to the head width, as a grayscale image."""
    if markup:
        return render_markup(text, size)
    font = ImageFont.load_default(size=size)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines = []
    for para in text.split("\n"):
        lines.extend(wrap_paragraph(para, font, probe, HEAD_PX - 20))
    line_h = int(size * 1.25)
    img = Image.new("L", (HEAD_PX, line_h * len(lines) + 20), 255)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((10, 10 + i * line_h), line, font=font, fill=0)
    return img


RULES = {"---": 2, "[thick]": 4}
FRAMES = ("[border]", "[box]")


def _star(draw, cx: float, cy: float, r: float) -> None:
    pts = []
    for i in range(10):
        ang = math.pi * i / 5 - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.42
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, fill=0)


def render_markup(text: str, size: int) -> Image.Image:
    """Slip markup (see README). One source line = one item; long text lines wrap."""
    source = text.replace("\r\n", "\n").strip("\n").split("\n")
    frame = None
    for token in FRAMES:  # [border] wins over [box] when both are present
        if any(line.strip() == token for line in source):
            frame = frame or token
    source = [line for line in source if line.strip() not in FRAMES]
    if not any(line.strip() for line in source):
        sys.exit("nothing to print")

    pad = {"[border]": 24, "[box]": 18}.get(frame, 10)
    max_w = HEAD_PX - 2 * pad
    body = ImageFont.load_default(size=size)
    title_size = round(size * 1.4)
    title = ImageFont.load_default(size=title_size)
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    body_h, title_h = int(size * 1.25), int(title_size * 1.25)

    items = []  # (kind, payload, height)
    for raw in source:
        line = raw.strip()
        if line in RULES:
            items.append(("rule", RULES[line], 12 + RULES[line]))
        elif line == "[ornament]":
            items.append(("ornament", None, 28))
        elif line == "[stars]":
            items.append(("stars", None, 36))
        elif line == "[gap]":
            items.append(("gap", None, size))
        elif line == "":
            items.append(("gap", None, max(6, size * 2 // 5)))
        elif line.startswith("# ") or line == "#":
            for part in wrap_paragraph(line[1:].strip(), title, probe, max_w, extra=2):
                items.append(("title", part, title_h))
        elif line.startswith("^ ") or line == "^":
            for part in wrap_paragraph(line[1:].strip(), body, probe, max_w):
                items.append(("center", part, body_h))
        else:
            for part in wrap_paragraph(raw.rstrip(), body, probe, max_w):
                items.append(("left", part, body_h))

    rows = sum(h for _, _, h in items) + 2 * pad
    img = Image.new("L", (HEAD_PX, rows), 255)
    d = ImageDraw.Draw(img)
    cx, y = HEAD_PX / 2, pad
    for kind, payload, h in items:
        mid = y + h / 2
        if kind == "title":
            w = probe.textlength(payload, font=title) + 2
            d.text(((HEAD_PX - w) / 2, y), payload, font=title, fill=0, stroke_width=1)
        elif kind == "center":
            d.text(((HEAD_PX - probe.textlength(payload, font=body)) / 2, y), payload, font=body, fill=0)
        elif kind == "left":
            d.text((pad, y), payload, font=body, fill=0)
        elif kind == "rule":
            d.rectangle([pad, mid - payload / 2, HEAD_PX - pad - 1, mid + payload / 2 - 1], fill=0)
        elif kind == "ornament":
            d.rectangle([pad, mid - 1, cx - 18, mid], fill=0)
            d.rectangle([cx + 18, mid - 1, HEAD_PX - pad - 1, mid], fill=0)
            d.polygon([(cx - 12, mid), (cx, mid - 12), (cx + 12, mid), (cx, mid + 12)], fill=0)
        elif kind == "stars":
            for i in range(5):
                _star(d, cx + (i - 2) * 44, mid, 15)
        y += h
    if frame == "[border]":
        d.rectangle([4, 4, HEAD_PX - 5, rows - 5], outline=0, width=3)
        d.rectangle([12, 12, HEAD_PX - 13, rows - 13], outline=0, width=1)
    elif frame == "[box]":
        d.rectangle([4, 4, HEAD_PX - 5, rows - 5], outline=0, width=2)
    return img


def load_image(path: str) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(path)).convert("L")
    height = max(1, round(img.height * HEAD_PX / img.width))
    return img.resize((HEAD_PX, height), Image.LANCZOS)


def to_raster(img: Image.Image) -> tuple[bytes, int]:
    """Dither to 1 bit (Floyd-Steinberg) and pack rows MSB-first, 1 = black."""
    bw = img.convert("1")
    px, rows = bw.load(), bw.height
    width_bytes = HEAD_PX // 8
    data = bytearray()
    for y in range(rows):
        row = bytearray(width_bytes)
        for x in range(HEAD_PX):
            if px[x, y] == 0:
                row[x // 8] |= 0x80 >> (x % 8)
        data += row
    return bytes(data), rows


async def find_printer(timeout: float = 15.0, attempts: int = 3):
    from bleak import BleakScanner

    # The printer is sometimes slow to advertise again after a disconnect.
    for _ in range(attempts):
        dev = await BleakScanner.find_device_by_filter(
            lambda d, adv: SERVICE_UUID in [u.lower() for u in adv.service_uuids]
            or (adv.local_name or d.name or "") == "D20",
            timeout=timeout,
        )
        if dev is not None:
            return dev
    sys.exit("D20 not found. Is it on, awake, and not connected to another app?")


async def print_raster(raster: bytes, rows: int, density: int) -> None:
    from bleak import BleakClient

    dev = await find_printer()
    done = asyncio.Event()

    def on_notify(_, data: bytearray) -> None:
        if bytes(data) == DONE_NOTIFY:
            done.set()

    async def send(c: BleakClient, data: bytes) -> None:
        for i in range(0, len(data), CHUNK):
            await c.write_gatt_char(CHAR_UUID, data[i:i + CHUNK], response=False)
            await asyncio.sleep(CHUNK_DELAY)

    header = bytes([0x1D, 0x76, 0x30, 0x00, HEAD_PX // 8, 0x00, rows & 0xFF, rows >> 8])
    steps = [
        bytes([0x10, 0xFF, 0x10, 0x00, density]),   # density 0-2 (effect is small)
        bytes.fromhex("10FF8400"),                  # paper type: gap/label
        bytes(12),                                  # wake-up
        bytes.fromhex("10FFFE01"),                  # enable printer
        header + raster,                            # GS v 0 raster image
        bytes.fromhex("1D0C"),                      # form feed
        bytes.fromhex("10FFFE45"),                  # stop print
    ]
    async with BleakClient(dev, timeout=20) as client:
        await client.start_notify(CHAR_UUID, on_notify)
        await asyncio.sleep(1)                      # status frame 01 01 02 B6 00 arrives here
        for step in steps:
            await send(client, step)
            await asyncio.sleep(0.5)
        try:
            await asyncio.wait_for(done.wait(), 30)
        except asyncio.TimeoutError:
            print("warning: no completion notification within 30 s", file=sys.stderr)
        await asyncio.sleep(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    t = sub.add_parser("text")
    t.add_argument("text")
    t.add_argument("--size", type=int, default=48)
    t.add_argument("--markup", action="store_true", help="enable slip markup (see README)")
    i = sub.add_parser("image")
    i.add_argument("path")
    for p in (t, i):
        p.add_argument("--density", type=int, choices=(0, 1, 2), default=1)
        p.add_argument("--save-preview", metavar="PNG", help="also write the dithered 1-bit image here")
        p.add_argument("--no-print", action="store_true", help="render only, do not touch Bluetooth")
    args = ap.parse_args()

    img = render_text(args.text, args.size, args.markup) if args.mode == "text" else load_image(args.path)
    raster, rows = to_raster(img)
    if args.save_preview:
        img.convert("1").save(args.save_preview)
    if args.no_print:
        print(f"rendered {HEAD_PX}x{rows} px (not printed)")
        return
    if rows > WARN_ROWS:
        print(f"warning: {rows} rows; prints over {WARN_ROWS} rows are untested", file=sys.stderr)
    print(f"printing {HEAD_PX}x{rows} px, density {args.density}")
    asyncio.run(print_raster(raster, rows, args.density))


if __name__ == "__main__":
    main()
